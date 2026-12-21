"""(2.80.1) Whether world_monitor/nm_data.json's mob ids are the game server's. The monitor follows each NM by its mob
id (the server add-on's live file gives the ids the running server uses), so ids made from older zone data point at
the wrong monster, a neighbour one or two numbers away, or at none. This happened in December 2026: an upstream merge
renumbered six Adoulin areas' monsters by 1 or 2, and 246 ids in nm_data.json kept the old numbers.

    python tools/nm_data_check.py [<game server folder>]      (tests/test_world_monitor_nm_ids.py runs it too)

Each NM must list exactly the spawns of its template that make_nm_data.py would list (the spawns the map server makes,
or all of them when it makes none), its map spots only those ids, and its placeholders spawns of other monsters.
When it fails: python tools/make_nm_data.py <game server folder>. Reading the zone data needs PyYAML and the kit's
build_mobdb_data.py (the zone data patches of the modules the server loads).
"""
import json
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NM_DATA = os.path.join(ROOT_DIR, "world_monitor", "nm_data.json")


def made(spawn, instanced):
    """Whether the map server makes a spawn (as make_nm_data.py's made()): it needs a spot, an area or a route, except
    in an instanced area, whose monsters come from the database."""
    return instanced or any(spawn.get(k) is not None for k in ("at", "region", "path", "circuit"))


def listed_ids(spawns, template, instanced):
    """The ids make_nm_data.py lists for a template: the spawns the server makes, else all of them."""
    mine = sorted(i for i, s in spawns.items() if s.get("template") == template)
    return [i for i in mine if made(spawns[i], instanced)] or mine


def problems(nms, zones, limit=4):
    """What differs between nm_data.json's NMs and the server's zone data, one line each (empty when they agree).
    nms: nm_data.json's "nms"; zones: {zone id: ({mob id: spawn dict}, instanced)}, None for an area the server has
    no zone data for. At most `limit` ids are named per line."""
    out = []
    for nm in nms:
        zid, name = nm["zone"], nm["name"]
        where = "%s (area %d)" % (name, zid)
        if zones.get(zid) is None:
            out.append("%s: the server has no zone data for its area" % where)
            continue
        spawns, instanced = zones[zid]
        template = name.replace(" ", "_")
        ids = list(nm.get("ids") or [])
        wrong = [i for i in ids if (spawns.get(i) or {}).get("template") != template]
        if wrong:
            out.append("%s: %d of its %d ids are other monsters or none in the server: %s; the server's are %s" % (
                where, len(wrong), len(ids), ", ".join("%d is %s" % (i, (spawns.get(i) or {}).get("template") or "none")
                                                       for i in wrong[:limit]),
                ", ".join(str(i) for i in listed_ids(spawns, template, instanced)[:limit]) or "none"))
            continue
        missing = [i for i in listed_ids(spawns, template, instanced) if i not in ids]
        if missing:
            out.append("%s: the server has %d spawn(s) it does not list: %s" % (
                where, len(missing), ", ".join(str(i) for i in missing[:limit])))
        stray = [s.get("id") for s in nm.get("spawn") or [] if s.get("id") not in ids]
        if stray:
            out.append("%s: map spot ids not among its ids: %s" % (where, ", ".join(str(i) for i in stray[:limit])))
        bad_ph = [i for i in nm.get("ph_ids") or [] if not (spawns.get(i) or {}).get("template")
                  or spawns[i]["template"] == template]
        if bad_ph:
            out.append("%s: placeholder ids that are no other monster in the server: %s" % (
                where, ", ".join(str(i) for i in bad_ph[:limit])))
    return out


def zone_data(server, zone_ids):
    """{zone id: ({mob id: spawn dict}, instanced) or None} from the server's data/zones/<area>/mobs.yaml and
    zone.yaml, with the zone data patches of the modules modules/init.txt loads (as the server merges them)."""
    import yaml
    import world_monitor_paths as paths
    if paths.KIT and paths.KIT not in sys.path:
        sys.path.insert(1, paths.KIT)
    import build_mobdb_data as mobdb
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)     # the C one reads the 248 areas in seconds

    def load(parts):
        core = mobdb.find_ci(os.path.join(server, "data"), *parts)
        doc = {}
        if core:
            with open(core, encoding="utf-8") as f:
                doc = yaml.load(f, Loader=loader) or {}
        for root in mobdb.module_data_roots(server):
            path = mobdb.find_ci(os.path.join(server, "modules"), *(root + parts))
            if path and os.path.isfile(path):
                with open(path, encoding="utf-8") as f:
                    doc = mobdb.merge_patch(doc or {}, yaml.load(f, Loader=loader) or {})
        return doc or {}

    with open(os.path.join(server, "data", "enums", "zone.yaml"), encoding="utf-8") as f:
        folder_of = {zid: folder for folder, zid in (yaml.load(f, Loader=loader) or {})["values"].items()}
    out = {}
    for zid in zone_ids:
        folder = folder_of.get(zid)
        if not folder or not os.path.exists(os.path.join(server, "data", "zones", folder, "mobs.yaml")):
            out[zid] = None
            continue
        spawns = {int(k): v for k, v in (load(["zones", folder, "mobs.yaml"]).get("spawns") or {}).items()
                  if isinstance(v, dict)}
        ztype = load(["zones", folder, "zone.yaml"]).get("type") or []
        out[zid] = (spawns, "instanced" in ztype)
    return out


def check_server(server, nm_data_path=NM_DATA):
    """problems() for the committed nm_data.json against a server folder."""
    with open(nm_data_path, encoding="utf-8") as f:
        nms = json.load(f)["nms"]
    return problems(nms, zone_data(server, sorted({n["zone"] for n in nms})))


if __name__ == "__main__":
    sys.path.insert(0, ROOT_DIR)
    import world_monitor_paths as wmp
    server = (sys.argv[1] if len(sys.argv) > 1 else wmp.server_dir()) or ""
    found = check_server(server)
    print("\n".join(found[:40]) + ("\n... and %d more" % (len(found) - 40) if len(found) > 40 else ""))
    print("%d NM(s) differ from the server's zone data%s" % (
        len(found), ": run python tools/make_nm_data.py %s" % server if found else ""))
    sys.exit(1 if found else 0)
