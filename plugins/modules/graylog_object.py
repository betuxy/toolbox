#!/usr/bin/python
# -*- coding: utf-8 -*-
# MIT-0
"""
graylog_object - create/update/delete a Graylog object through the REST API.

Objects are found by TITLE. Everything the role creates gets the MARKER in its
description -> "prune" only deletes such objects, never ones created by hand.

kind:   input | index_set | stream | notification | event_definition | dashboard
        | pipeline_rule | pipeline
state:  present | absent | prune  (prune: delete all marked objects of this kind
        whose title is NOT in keep)
"""

DOCUMENTATION = r"""
module: graylog_object
short_description: Manage a Graylog object (input, index set, stream, notification, alert, dashboard)
description:
  - Creates, updates or deletes a Graylog object through the REST API.
  - Objects are found by title. Everything created by this module is marked in its description,
    so O(state=prune) never deletes objects that were created by hand.
author:
  - betuxy (@betuxy)
options:
  url: {type: str, required: true, description: "API base, e.g. https://graylog:9000/api"}
  user: {type: str, required: true, description: "User or API token"}
  password: {type: str, required: true, description: "Password; with an API token the word token"}
  validate_certs: {type: bool, default: true, description: "Verify the TLS certificate of the API"}
  ca_path: {type: str, description: "CA file used to verify the API certificate"}
  kind:
    type: str
    required: true
    choices: [input, index_set, stream, notification, event_definition, dashboard, pipeline_rule, pipeline]
    description: "Kind of object"
  title: {type: str, description: "Title of the object"}
  state:
    type: str
    default: present
    choices: [present, absent, prune]
    description: "V(prune) deletes all marked objects of this kind whose title is not in O(keep)"
  spec: {type: dict, default: {}, description: "Desired state, depending on O(kind)"}
  keep: {type: list, elements: str, default: [], description: "Titles to keep, only with O(state=prune)"}
"""

EXAMPLES = r"""
- name: Create a dashboard
  betuxy.toolbox.graylog_object:
    url: https://graylog.example.net/api
    user: admin
    password: "{{ graylog_api_password }}"
    kind: dashboard
    title: Web
    spec:
      title: Web
      widgets:
        - {title: Requests, type: line, query: "log_type:access", split_by: [status_class]}
"""

import json
import re
import ssl
import urllib.error
import urllib.request

from ansible.module_utils.basic import AnsibleModule

MARKER = "[ansible:betuxy.toolbox.graylog_setup]"
ALL_MESSAGES_STREAM = "000000000000000000000001"
ALL_EVENTS_STREAM = "000000000000000000000002"

PRIORITY = {"low": 1, "medium": 2, "normal": 2, "high": 3}
DURATION = re.compile(r"^(\d+)\s*(s|m|h|d)$")
CONDITION = re.compile(
    r"^\s*(count|avg|sum|min|max|card|latest|stddev|percentile)\(\s*([\w.@-]*)\s*\)\s*(<=|>=|==|<|>)\s*(-?[\d.]+)\s*$"
)


class GraylogError(Exception):
    pass


class Api(object):
    def __init__(self, module):
        p = module.params
        self.base = p["url"].rstrip("/")
        self.auth = (
            "Basic "
            + __import__("base64")
            .b64encode(("%s:%s" % (p["user"], p["password"])).encode())
            .decode()
        )
        if p["ca_path"]:
            self.ctx = ssl.create_default_context(cafile=p["ca_path"])
        elif not p["validate_certs"]:
            self.ctx = ssl._create_unverified_context()
        else:
            self.ctx = None

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base + path,
            data=data,
            method=method,
            headers={
                "Authorization": self.auth,
                "Accept": "application/json",
                "Content-Type": "application/json",
                "X-Requested-By": "ansible-betuxy.toolbox.graylog_setup",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30, context=self.ctx) as r:
                raw = r.read()
                return json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raise GraylogError(
                "%s %s -> HTTP %s: %s"
                % (method, path, e.code, e.read().decode(errors="replace")[:800])
            )
        except urllib.error.URLError as e:
            raise GraylogError("%s %s -> %s" % (method, path, e.reason))


# --------------------------------------------------------------------------- helpers
def duration_ms(v):
    if isinstance(v, int):
        return v
    m = DURATION.match(str(v).strip())
    if not m:
        raise GraylogError(
            "Duration '%s' not understood (examples: 30s, 5m, 26h, 7d)" % v
        )
    return (
        int(m.group(1))
        * {"s": 1000, "m": 60000, "h": 3600000, "d": 86400000}[m.group(2)]
    )


def same(want, have):
    """want is a subset of have (numbers compared loosely, lists in order)."""
    if isinstance(want, dict):
        return isinstance(have, dict) and all(
            same(v, have.get(k)) for k, v in want.items()
        )
    if isinstance(want, list):
        return (
            isinstance(have, list)
            and len(want) == len(have)
            and all(same(a, b) for a, b in zip(want, have))
        )
    if isinstance(want, bool) or isinstance(have, bool):
        return want == have
    if isinstance(want, (int, float)) and isinstance(have, (int, float)):
        return float(want) == float(have)
    return want == have


def described(desc):
    desc = (desc or "").strip()
    return (desc + " " + MARKER).strip() if MARKER not in desc else desc


# --------------------------------------------------------------------------- kinds
class Kind(object):
    list_path = None
    list_key = None
    item_path = None  # with {id}

    def __init__(self, api):
        self.api = api

    def all(self):
        return self.api.call("GET", self.list_path)[self.list_key]

    def find(self, title):
        hits = [o for o in self.all() if o.get("title") == title]
        if len(hits) > 1:
            raise GraylogError(
                "Title '%s' exists %d times - clean up in Graylog" % (title, len(hits))
            )
        return hits[0] if hits else None

    def is_managed(self, obj):
        return MARKER in (obj.get("description") or "")

    def delete(self, obj):
        self.api.call("DELETE", self.item_path.format(id=obj["id"]))

    # every class must implement this
    def desired(self, title, spec):
        raise NotImplementedError

    def compare_view(self, obj):
        return obj

    def compare_body(self, body):
        return body

    def create(self, body):
        raise NotImplementedError

    def update(self, obj, body):
        raise NotImplementedError

    def after_write(self, obj_id, spec, existing):
        return False


class Input(Kind):
    list_path, list_key, item_path = "/system/inputs", "inputs", "/system/inputs/{id}"

    def desired(self, title, spec):
        self._want_cfg = spec.get("configuration", {})
        return {
            "title": title,
            "type": spec["type"],
            "global": spec.get("global", True),
            "configuration": self._want_cfg,
        }

    def compare_view(self, obj):
        # Graylog returns secret fields (tls_key_password ...) only as {"is_set": bool}.
        # Comparison: not set == "" ; set == desired value (cannot be checked).
        cfg = {}
        for k, v in (obj.get("attributes") or {}).items():
            cfg[k] = (
                ("" if not v.get("is_set") else self._want_cfg.get(k, ""))
                if isinstance(v, dict) and "is_set" in v
                else v
            )
        return {
            "title": obj["title"],
            "type": obj["type"],
            "global": obj.get("global"),
            "configuration": cfg,
        }

    def is_managed(self, obj):
        return False  # inputs have no description -> never delete automatically

    def create(self, body):
        return self.api.call("POST", "/system/inputs", body)["id"]

    def update(self, obj, body):
        self.api.call("PUT", "/system/inputs/%s" % obj["id"], body)


class IndexSet(Kind):
    list_path, list_key, item_path = (
        "/system/indices/index_sets?limit=500",
        "index_sets",
        "/system/indices/index_sets/{id}",
    )

    def desired(self, title, spec):
        days = int(spec["retention_days"])
        maxd = days + max(1, days // 4)
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "index_prefix": spec["index_prefix"],
            "shards": spec.get("shards", 1),
            "replicas": spec.get("replicas", 0),
            "index_analyzer": "standard",
            "index_optimization_max_num_segments": 1,
            "index_optimization_disabled": False,
            "field_type_refresh_interval": 5000,
            "writable": True,
            "use_legacy_rotation": False,
            "data_tiering": {
                "type": "hot_only",
                "index_lifetime_min": "P%dD" % days,
                "index_lifetime_max": "P%dD" % maxd,
            },
        }

    def create(self, body):
        body = dict(
            body,
            creation_date=__import__("datetime")
            .datetime.utcnow()
            .strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        )
        return self.api.call("POST", "/system/indices/index_sets", body)["id"]

    def update(self, obj, body):
        if obj.get("index_prefix") != body["index_prefix"]:
            raise GraylogError(
                "Index set '%s': index_prefix cannot be changed (%s -> %s)"
                % (obj["title"], obj.get("index_prefix"), body["index_prefix"])
            )
        merged = dict(obj)
        merged.update(body)
        if obj.get("default"):
            merged["description"] = obj.get(
                "description"
            )  # do not mark the default set (never prune it)
        self.api.call("PUT", "/system/indices/index_sets/%s" % obj["id"], merged)

    def compare_view(self, obj):
        v = dict(obj)
        if obj.get("default"):
            v["description"] = described(
                obj.get("description")
            )  # the default set stays unmarked
        return v

    def is_managed(self, obj):
        return MARKER in (obj.get("description") or "") and not obj.get("default")

    def delete(self, obj):
        # Only remove the index set; the indices (data) stay in OpenSearch
        self.api.call(
            "DELETE", "/system/indices/index_sets/%s?delete_indices=false" % obj["id"]
        )


class Stream(Kind):
    list_path, list_key, item_path = "/streams", "streams", "/streams/{id}"

    def __init__(self, api):
        super(Stream, self).__init__(api)
        self._index_sets = None

    def index_set_id(self, title):
        if not title:
            sets = self.api.call("GET", "/system/indices/index_sets?limit=500")[
                "index_sets"
            ]
            return next(s["id"] for s in sets if s.get("default"))
        s = IndexSet(self.api).find(title)
        if not s:
            raise GraylogError("Index set '%s' not found (create it first)" % title)
        return s["id"]

    @staticmethod
    def rule(r):
        types = {
            "exact": 1,
            "regex": 2,
            "greater": 3,
            "smaller": 4,
            "present": 5,
            "contains": 6,
            "always": 7,
            "match_input": 8,
        }
        t = r.get("type", "exact")
        return {
            "field": r["field"],
            "type": types.get(t, t),
            "value": str(r.get("value", "")),
            "inverted": bool(r.get("inverted", False)),
            "description": r.get("description", ""),
        }

    def desired(self, title, spec):
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "matching_type": spec.get("matching_type", "AND"),
            "remove_matches_from_default_stream": spec.get("remove_from_default", True),
            "index_set_id": self.index_set_id(spec.get("index_set")),
            "rules": sorted(
                [self.rule(r) for r in spec.get("rules", [])],
                key=lambda r: (r["field"], r["value"]),
            ),
        }

    def compare_view(self, obj):
        v = dict(obj)
        v["rules"] = [
            {
                "field": r["field"],
                "type": r["type"],
                "value": str(r.get("value") or ""),
                "inverted": r.get("inverted", False),
                "description": r.get("description") or "",
            }
            for r in sorted(
                obj.get("rules", []), key=lambda r: (r["field"], str(r.get("value")))
            )
        ]
        v["disabled"] = obj.get("disabled")
        return v

    def create(self, body):
        return self.api.call("POST", "/streams", body)["stream_id"]

    def update(self, obj, body):
        upd = {
            k: body[k]
            for k in (
                "title",
                "description",
                "matching_type",
                "remove_matches_from_default_stream",
                "index_set_id",
            )
        }
        self.api.call("PUT", "/streams/%s" % obj["id"], upd)
        want = body["rules"]
        have = obj.get("rules", [])
        key = lambda r: (
            r["field"],
            int(r["type"]),
            str(r.get("value") or ""),
            bool(r.get("inverted")),
        )
        want_keys = [key(r) for r in want]
        for r in have:
            if key(r) not in want_keys:
                self.api.call("DELETE", "/streams/%s/rules/%s" % (obj["id"], r["id"]))
        have_keys = [key(r) for r in have]
        for r in want:
            if key(r) not in have_keys:
                self.api.call("POST", "/streams/%s/rules" % obj["id"], r)

    def after_write(self, obj_id, spec, existing):
        if existing is None or existing.get("disabled"):
            self.api.call("POST", "/streams/%s/resume" % obj_id)
            return True
        return False


class Notification(Kind):
    list_path, list_key, item_path = (
        "/events/notifications?per_page=1000",
        "notifications",
        "/events/notifications/{id}",
    )

    def desired(self, title, spec):
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "config": spec["config"],
        }

    def create(self, body):
        return self.api.call("POST", "/events/notifications", body)["id"]

    def update(self, obj, body):
        self.api.call(
            "PUT", "/events/notifications/%s" % obj["id"], dict(body, id=obj["id"])
        )


class EventDefinition(Kind):
    list_path, list_key, item_path = (
        "/events/definitions?per_page=5000",
        "event_definitions",
        "/events/definitions/{id}",
    )

    def ids(self, kind_cls, titles, what):
        out = []
        for t in titles or []:
            o = kind_cls(self.api).find(t)
            if not o:
                raise GraylogError("%s '%s' not found" % (what, t))
            out.append(o["id"])
        return out

    def desired(self, title, spec):
        m = CONDITION.match(spec["condition"])
        if not m:
            raise GraylogError(
                "Condition '%s' not understood (examples: 'count() > 30', 'avg(duration_ms) > 2000')"
                % spec["condition"]
            )
        func, field, op, value = m.groups()
        series_id = "%s-%s" % (func, field)
        series = {"id": series_id, "type": func}
        if field:
            series["field"] = field
        window = duration_ms(spec.get("window", "5m"))
        every = duration_ms(spec.get("every", min(window, 60000)))
        prio = spec.get("priority", "medium")
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "priority": PRIORITY.get(prio, prio),
            "alert": True,
            "config": {
                "type": "aggregation-v1",
                "query": spec["query"],
                "query_parameters": [],
                "streams": self.ids(Stream, spec.get("streams"), "Stream"),
                "filters": [],
                "search_within_ms": window,
                "execute_every_ms": every,
                "group_by": spec.get("group_by", []),
                "series": [series],
                "conditions": {
                    "expression": {
                        "expr": op,
                        "left": {"expr": "number-ref", "ref": series_id},
                        "right": {"expr": "number", "value": float(value)},
                    }
                },
                "event_limit": spec.get("event_limit", 100),
            },
            "field_spec": {},
            "key_spec": [],
            "notification_settings": {
                "grace_period_ms": duration_ms(spec.get("grace", "15m")),
                "backlog_size": spec.get("backlog", 5),
            },
            "notifications": [
                {"notification_id": i}
                for i in self.ids(
                    Notification, spec.get("notifications"), "Benachrichtigung"
                )
            ],
            "storage": [
                {"type": "persist-to-streams-v1", "streams": [ALL_EVENTS_STREAM]}
            ],
        }

    def compare_view(self, obj):
        v = dict(obj)
        v["notifications"] = [
            {"notification_id": n["notification_id"]}
            for n in obj.get("notifications", [])
        ]
        return v

    def create(self, body):
        return self.api.call("POST", "/events/definitions?schedule=true", body)["id"]

    def update(self, obj, body):
        self.api.call(
            "PUT",
            "/events/definitions/%s?schedule=true" % obj["id"],
            dict(body, id=obj["id"]),
        )


class PipelineRule(Kind):
    """spec: {source, description}. The title is part of the source (rule "<title>")."""

    list_path, list_key, item_path = (
        "/system/pipelines/rule",
        None,
        "/system/pipelines/rule/{id}",
    )

    def all(self):
        return self.api.call("GET", self.list_path)

    def desired(self, title, spec):
        src = spec["source"].strip() + "\n"
        if 'rule "%s"' % title not in src:
            raise GraylogError('Rule: source must start with rule "%s"' % title)
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "source": src,
        }

    def create(self, body):
        return self.api.call("POST", "/system/pipelines/rule", body)["id"]

    def update(self, obj, body):
        self.api.call(
            "PUT", "/system/pipelines/rule/%s" % obj["id"], dict(body, id=obj["id"])
        )


class Pipeline(PipelineRule):
    """spec: {source, description, streams: [stream titles], all_messages: bool}
    streams = the streams the pipeline is connected to."""

    list_path, item_path = (
        "/system/pipelines/pipeline",
        "/system/pipelines/pipeline/{id}",
    )

    def desired(self, title, spec):
        src = spec["source"].strip() + "\n"
        if 'pipeline "%s"' % title not in src:
            raise GraylogError('Pipeline: source must start with pipeline "%s"' % title)
        return {
            "title": title,
            "description": described(spec.get("description", "")),
            "source": src,
        }

    def create(self, body):
        return self.api.call("POST", "/system/pipelines/pipeline", body)["id"]

    def update(self, obj, body):
        self.api.call(
            "PUT", "/system/pipelines/pipeline/%s" % obj["id"], dict(body, id=obj["id"])
        )

    def connected(self, pid):
        return sorted(
            c["stream_id"]
            for c in self.api.call("GET", "/system/pipelines/connections")
            if pid in (c.get("pipeline_ids") or [])
        )

    def connect(self, pid, stream_ids):
        self.api.call(
            "POST",
            "/system/pipelines/connections/to_pipeline",
            {"pipeline_id": pid, "stream_ids": sorted(stream_ids)},
        )

    def after_write(self, obj_id, spec, existing):
        by_title = {o["title"]: o["id"] for o in Stream(self.api).all()}
        missing = [t for t in spec.get("streams", []) if t not in by_title]
        if missing:
            raise GraylogError(
                "Pipeline: stream not found (create it first): %s" % missing
            )
        want = set(by_title[t] for t in spec.get("streams", []))
        if spec.get("all_messages", True):
            want.add(ALL_MESSAGES_STREAM)
        if sorted(want) != self.connected(obj_id):
            self.connect(obj_id, want)
            return True
        return False

    def delete(self, obj):
        self.connect(obj["id"], [])
        self.api.call("DELETE", self.item_path.format(id=obj["id"]))


class Dashboard(Kind):
    """Dashboard from a compact description (see README):
    widgets: [{title, type: table|bar|line|area|pie|number|messages, query, group_by, split_by,
               over_time, series, limit, timerange, fields, width, height}]"""

    list_path, list_key, item_path = (
        "/dashboards?per_page=1000",
        "elements",
        "/views/{id}",
    )
    VIS = {
        "table": "table",
        "bar": "bar",
        "line": "line",
        "area": "area",
        "pie": "pie",
        "number": "numeric",
    }
    VIS_CFG = {
        "line": {"interpolation": "linear", "axis_type": "linear"},
        "area": {"interpolation": "linear", "axis_type": "linear"},
        "bar": {"barmode": "group", "axis_type": "linear"},
    }
    SERIES = re.compile(
        r"^(count|avg|sum|min|max|card|latest|stddev|variance|percentile)\(\s*([\w.@-]*)\s*(?:,\s*([\d.]+))?\s*\)$"
    )

    @staticmethod
    def uid(*parts):
        return str(
            __import__("uuid").uuid5(
                __import__("uuid").NAMESPACE_URL,
                "betuxy.toolbox.graylog_setup/" + "/".join(parts),
            )
        )

    @staticmethod
    def seconds(v):
        return duration_ms(v) // 1000

    def series(self, txt):
        m = self.SERIES.match(txt.replace(" ", ""))
        if not m:
            raise GraylogError(
                "Series '%s' not understood (count(), avg(field), percentile(field,95) ...)"
                % txt
            )
        func, field, pct = m.groups()
        sid = (
            "%s(%s)" % (func, field + ("," + pct if pct else ""))
            if field
            else "%s()" % func
        )
        st = {"type": func, "id": sid, "field": field or None}
        if pct:
            st["percentile"] = float(pct)
        return sid, st

    def desired(self, title, spec):
        default_tr = spec.get("timerange", "1d")
        qid = self.uid(title, "query")
        widgets, mapping, positions, titles, search_types = [], {}, {}, {}, []
        col, row, row_h = 1, 1, 0
        for i, w in enumerate(spec.get("widgets", [])):
            wid, sid = self.uid(title, "w%d" % i), self.uid(title, "st%d" % i)
            kind = w.get("type", "table")
            tr = {
                "type": "relative",
                "range": self.seconds(w.get("timerange", default_tr)),
            }
            q = {"type": "elasticsearch", "query_string": w.get("query", "")}
            streams = [s for s in (w.get("streams") or [])]
            if kind == "messages":
                fields = w.get("fields", ["timestamp", "source", "message"])
                cfg = {
                    "fields": fields,
                    "show_message_row": True,
                    "show_summary": False,
                    "decorators": [],
                    "sort": [
                        {
                            "type": "pivot",
                            "field": "timestamp",
                            "direction": "Descending",
                        }
                    ],
                    "units": {},
                }
                st = {
                    "id": sid,
                    "type": "messages",
                    "name": None,
                    "query": q,
                    "timerange": tr,
                    "streams": streams,
                    "filter": None,
                    "filters": [],
                    "limit": w.get("limit", 150),
                    "offset": 0,
                    "sort": [{"field": "timestamp", "order": "DESC"}],
                    "decorators": [],
                }
                wtype, width, height = (
                    "messages",
                    w.get("width", 12),
                    w.get("height", 5),
                )
            else:
                ser = [self.series(x) for x in w.get("series", ["count()"])]
                if w.get("over_time") or kind in ("line", "area"):
                    rp = [
                        {
                            "fields": ["timestamp"],
                            "type": "time",
                            "config": {"interval": {"type": "auto", "scaling": 1.0}},
                        }
                    ]
                    rg = [
                        {
                            "type": "time",
                            "fields": ["timestamp"],
                            "interval": {"type": "auto", "scaling": 1.0},
                        }
                    ]
                elif w.get("group_by"):
                    rp = [
                        {
                            "fields": w["group_by"],
                            "type": "values",
                            "config": {"limit": w.get("limit", 15)},
                        }
                    ]
                    rg = [
                        {
                            "type": "values",
                            "fields": w["group_by"],
                            "limit": w.get("limit", 15),
                        }
                    ]
                else:
                    rp, rg = [], []
                cp = (
                    [
                        {
                            "fields": w["split_by"],
                            "type": "values",
                            "config": {"limit": w.get("split_limit", 10)},
                        }
                    ]
                    if w.get("split_by")
                    else []
                )
                cg = (
                    [
                        {
                            "type": "values",
                            "fields": w["split_by"],
                            "limit": w.get("split_limit", 10),
                        }
                    ]
                    if w.get("split_by")
                    else []
                )
                # total column/line only for tables; in charts with split_by it gets in the way
                rollup = kind in ("table", "number") or not cp
                sort = []
                if rp and rp[0]["type"] == "values":
                    sort = [
                        {
                            "type": "series",
                            "field": ser[0][0],
                            "direction": "Descending",
                        }
                    ]
                cfg = {
                    "row_pivots": rp,
                    "column_pivots": cp,
                    "series": [
                        {"config": {"name": None}, "function": sid_} for sid_, _ in ser
                    ],
                    "sort": sort,
                    "visualization": self.VIS.get(kind, "table"),
                    "visualization_config": self.VIS_CFG.get(kind),
                    "formatting_settings": None,
                    "rollup": rollup,
                    "event_annotation": False,
                    "units": {},
                }
                st = {
                    "id": sid,
                    "type": "pivot",
                    "name": "chart",
                    "query": q,
                    "timerange": tr,
                    "streams": streams,
                    "filter": None,
                    "filters": [],
                    "row_groups": rg,
                    "column_groups": cg,
                    "series": [x for _, x in ser],
                    "rollup": rollup,
                    "sort": (
                        [
                            {
                                "type": "series",
                                "field": ser[0][0],
                                "direction": "Descending",
                            }
                        ]
                        if sort
                        else []
                    ),
                }
                wtype = "aggregation"
                width = w.get("width", 12 if kind in ("line", "area") else 6)
                height = w.get("height", 3 if kind == "number" else 4)
            if col + width > 13:
                col, row, row_h = 1, row + row_h, 0
            positions[wid] = {"col": col, "row": row, "height": height, "width": width}
            col += width
            row_h = max(row_h, height)
            if col > 12:
                col, row, row_h = 1, row + row_h, 0
            widgets.append(
                {
                    "id": wid,
                    "type": wtype,
                    "filter": None,
                    "filters": [],
                    "timerange": tr,
                    "query": q,
                    "streams": streams,
                    "stream_categories": [],
                    "config": cfg,
                }
            )
            mapping[wid] = [sid]
            titles[wid] = w["title"]
            search_types.append(st)
        state = {
            qid: {
                "selected_fields": None,
                "static_message_list_id": None,
                "titles": {"widget": titles, "tab": {"title": spec.get("tab", title)}},
                "widgets": widgets,
                "widget_mapping": mapping,
                "positions": positions,
                "formatting": {"highlighting": []},
                "display_mode_settings": {"positions": {}},
            }
        }
        search = {
            "queries": [
                {
                    "id": qid,
                    "query": {"type": "elasticsearch", "query_string": ""},
                    "timerange": {
                        "type": "relative",
                        "range": self.seconds(default_tr),
                    },
                    "search_types": search_types,
                }
            ],
            "parameters": [],
        }
        search["id"] = (
            __import__("hashlib")
            .md5(json.dumps(search, sort_keys=True).encode())
            .hexdigest()[:24]
        )
        return {
            "type": "DASHBOARD",
            "title": title,
            "summary": spec.get("summary", ""),
            "description": described(spec.get("description", "")),
            "properties": [],
            "requires": {},
            "state": state,
            "_search": search,
        }

    @staticmethod
    def by_id(view):
        # Graylog stores widgets in its own order -> compare by ID
        v = dict(view)
        v["state"] = {
            q: dict(st, widgets={w["id"]: w for w in st.get("widgets", [])})
            for q, st in (view.get("state") or {}).items()
        }
        return v

    def compare_body(self, body):
        # search ID = hash of the content -> comparing IDs is enough
        return self.by_id(dict(body, _search={"id": body["_search"]["id"]}))

    def _view(self, obj):
        res = self.api.call("GET", "/views/%s" % obj["id"])
        if (
            isinstance(res, dict)
            and "entity" in res
            and isinstance(res["entity"], dict)
        ):
            return res["entity"]
        return res

    def compare_view(self, obj):
        v = self._view(obj)
        v["_search"] = {"id": v.get("search_id")}
        return self.by_id(v)

    def _put_search(self, body):
        search = body.pop("_search")
        try:
            self.api.call("GET", "/views/search/%s" % search["id"])
        except GraylogError:
            self.api.call("POST", "/views/search", search)
        body["search_id"] = search["id"]
        return body

    def create(self, body):
        entity = self._put_search(dict(body))
        try:
            res = self.api.call(
                "POST",
                "/views",
                {
                    "entity": entity,
                    "share_request": {"selected_grantee_capabilities": {}},
                },
            )
        except GraylogError:
            try:
                res = self.api.call("POST", "/views", {"entity": entity})
            except GraylogError:
                res = self.api.call("POST", "/views", entity)
        if isinstance(res, dict):
            return res.get("id") or (res.get("entity", {}).get("id"))
        return res

    def update(self, obj, body):
        b = self._put_search(dict(body))
        payload = dict(b, id=obj["id"])
        try:
            self.api.call("PUT", "/views/%s" % obj["id"], payload)
        except GraylogError:
            self.api.call("PUT", "/views/%s" % obj["id"], {"entity": payload})

    def delete(self, obj):
        self.api.call("DELETE", "/views/%s" % obj["id"])


KINDS = {
    "input": Input,
    "index_set": IndexSet,
    "stream": Stream,
    "notification": Notification,
    "event_definition": EventDefinition,
    "dashboard": Dashboard,
    "pipeline_rule": PipelineRule,
    "pipeline": Pipeline,
}


def main():
    module = AnsibleModule(
        argument_spec=dict(
            url=dict(type="str", required=True),
            user=dict(type="str", required=True),
            password=dict(type="str", required=True, no_log=True),
            validate_certs=dict(type="bool", default=True),
            ca_path=dict(type="str"),
            kind=dict(type="str", required=True, choices=list(KINDS)),
            title=dict(type="str"),
            state=dict(
                type="str", default="present", choices=["present", "absent", "prune"]
            ),
            spec=dict(type="dict", default={}),
            keep=dict(type="list", elements="str", default=[]),
        ),
        required_if=[("state", "present", ["title"]), ("state", "absent", ["title"])],
        supports_check_mode=True,
    )
    p = module.params
    api = Api(module)
    kind = KINDS[p["kind"]](api)

    try:
        if p["state"] == "prune":
            gone = [
                o
                for o in kind.all()
                if kind.is_managed(o) and o.get("title") not in p["keep"]
            ]
            if not module.check_mode:
                for o in gone:
                    kind.delete(o)
            module.exit_json(changed=bool(gone), deleted=[o["title"] for o in gone])

        existing = kind.find(p["title"])
        if p["state"] == "absent":
            if existing and not module.check_mode:
                kind.delete(existing)
            module.exit_json(changed=bool(existing))

        body = kind.desired(p["title"], p["spec"])
        if existing is None:
            if module.check_mode:
                module.exit_json(
                    changed=True,
                    diff={
                        "before": "",
                        "after": json.dumps(body, indent=2, sort_keys=True) + "\n",
                    },
                )
            obj_id = kind.create(body)
            kind.after_write(obj_id, p["spec"], None)
            module.exit_json(
                changed=True,
                id=obj_id,
                diff={
                    "before": "",
                    "after": json.dumps(body, indent=2, sort_keys=True) + "\n",
                },
            )

        have = kind.compare_view(existing)
        want = kind.compare_body(body)
        changed = not same(want, have)
        extra = False
        if changed and not module.check_mode:
            kind.update(existing, body)
        if not module.check_mode:
            extra = kind.after_write(existing["id"], p["spec"], existing)
        before = {k: have.get(k) for k in want}
        module.exit_json(
            changed=changed or extra,
            id=existing["id"],
            diff=(
                {
                    "before": json.dumps(before, indent=2, sort_keys=True) + "\n",
                    "after": json.dumps(want, indent=2, sort_keys=True) + "\n",
                }
                if changed
                else {}
            ),
        )
    except GraylogError as e:
        module.fail_json(msg=str(e))


if __name__ == "__main__":
    main()
