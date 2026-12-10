#!/usr/bin/env python3
#==============================================================#
# File      :   grafana.py
# Desc      :   dump/load/init grafana dashboards
# Ctime     :   2022-11-23
# Mtime     :   2026-01-29
# Path      :   files/grafana/grafana.py
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
import os, sys, json, copy, re

# grafana access info
ENDPOINT = os.environ.get("GRAFANA_ENDPOINT", 'http://i.pigsty/ui')
USERNAME = os.environ.get("GRAFANA_USERNAME", 'admin')
PASSWORD = os.environ.get("GRAFANA_PASSWORD", 'pigsty')
CREATE_FOLDERS = True
IGNORED_DIRS = {'__pycache__'}

METADB_PASSWORD = 'DBUser.Viewer'
DEFAULT_DATASOURCES = {
    'ds-prometheus': {'uid': 'ds-prometheus', 'orgId': 1, 'name': 'Prometheus', 'type': 'prometheus', 'typeName': 'Prometheus', 'typeLogoUrl': 'public/app/plugins/datasource/prometheus/img/prometheus_logo.svg', 'access': 'proxy',
     'url': 'http://127.0.0.1:9058', 'user': '', 'database': '', 'basicAuth': False, 'isDefault': True, 'jsonData': {'queryTimeout': '60s', 'timeInterval': '2s', 'tlsAuth': False, 'tlsAuthWithCACert': False}, 'readOnly': False},
    'ds-meta': {'uid': 'ds-meta', 'orgId': 1, 'name': 'Meta', 'type': 'postgres', 'typeName': 'PostgreSQL', 'access': 'proxy', 'url': '127.0.0.1:5432', 'user': 'dbuser_view', 'database': 'meta', 'basicAuth': False, 'isDefault': False, 'readOnly': True,
     'jsonData': {'connMaxLifetime': 14400, 'maxIdleConns': 10, 'maxOpenConns': 64,  'postgresVersion': 1500, 'sslmode': 'require', 'tlsAuth': False, 'tlsAuthWithCACert': False}, 'secureJsonData': { 'password': METADB_PASSWORD }},
    'ds-vlogs': {'uid': 'ds-vlogs', 'orgId': 1, 'name': 'Logs', 'type': 'victoriametrics-logs-datasource', 'typeName': 'VictoriaLogs', 'access': 'proxy', 'url': 'http://127.0.0.1:9428', 'basicAuth': False, 'isDefault': False, 'jsonData': {}, 'readOnly': False}}


def is_ignored_dir(name):
    return name in IGNORED_DIRS


def list_dashboard_dir(path):
    return [name for name in os.listdir(path) if not is_ignored_dir(name)]



##########################################
# generic api
##########################################
def get(path):
    return resource_request('GET', 'api/' + path).json()


def post(path, payload={}):
    return resource_request('POST', 'api/' + path, payload).json()


def put(path, payload={}):
    return resource_request('PUT', 'api/' + path, payload).json()


def delete(path):
    return resource_request('DELETE', 'api/' + path).json()


def resource_request(method, path, payload=None):
    """Send an authenticated request. Offline dashboard rendering only needs the standard library."""
    import requests

    return requests.request(
        method,
        "%s/%s" % (ENDPOINT.rstrip('/'), path.lstrip('/')),
        auth=requests.auth.HTTPBasicAuth(USERNAME, PASSWORD),
        headers={'Content-Type': 'application/json'},
        json=payload
    )


##########################################
# grafana api
##########################################


# Dashboard ----------------->
def get_dashboard(uid):
    return get('dashboards/uid/%s' % uid)


def is_dashboard_v2(d):
    return d.get("kind") == "Dashboard" and d.get("apiVersion", "").startswith("dashboard.grafana.app/v2")


def dashboard_v2_raw(d, folder=None):
    """Strip server-managed metadata from a Dashboard V2 resource."""
    raw = copy.deepcopy(d)
    metadata = raw.get("metadata", {})
    annotations = metadata.get("annotations", {})
    clean_annotations = {}
    if annotations.get("grafana.app/message"):
        clean_annotations["grafana.app/message"] = annotations["grafana.app/message"]
    folder_uid = folder if folder is not None else annotations.get("grafana.app/folder")
    if folder_uid:
        clean_annotations["grafana.app/folder"] = folder_uid
    raw["apiVersion"] = "dashboard.grafana.app/v2"
    raw["kind"] = "Dashboard"
    raw["metadata"] = {
        "name": metadata["name"],
        "namespace": metadata.get("namespace", "default"),
        "annotations": clean_annotations,
    }
    return raw


def get_dashboard_v2(uid):
    response = resource_request('GET', 'apis/dashboard.grafana.app/v2/namespaces/default/dashboards/%s' % uid)
    response.raise_for_status()
    return response.json()


def add_dashboard_v2(d, folder=None):
    """Create or replace a Dashboard V2 resource, preserving tab layouts and section variables."""
    raw = dashboard_v2_raw(d, folder)
    namespace = raw["metadata"].get("namespace", "default")
    name = raw["metadata"]["name"]
    item_path = 'apis/dashboard.grafana.app/v2/namespaces/%s/dashboards/%s' % (namespace, name)
    response = resource_request('GET', item_path)
    if response.status_code == 404:
        collection_path = 'apis/dashboard.grafana.app/v2/namespaces/%s/dashboards' % namespace
        response = resource_request('POST', collection_path, raw)
    else:
        response.raise_for_status()
        response = resource_request('PUT', item_path, raw)
    response.raise_for_status()
    return response.json()


def add_dashboard(d, folder=None):
    """put raw dashboard"""
    if is_dashboard_v2(d):
        return add_dashboard_v2(d, folder)
    d["id"] = None
    payload = {"dashboard": d, "overwrite": True}
    if CREATE_FOLDERS:
        if folder is not None and folder != "":
            payload["folderUid"] = folder
        else:
            payload["folderId"] = 0
    return post('dashboards/db', payload)


def del_dashboard(uid):
    return delete('dashboards/uid/%s' % uid)


def list_dashboards():
    return get('search')


def list_datasources():
    return get('datasources')


def get_dashboard_id_by_uid(uid):
    return get_dashboard(uid)["dashboard"]["id"]


def star_dashboard(id):
    return post('user/stars/dashboard/%s' % id)


def star_dashboard_by_uid(uid):
    return post('user/stars/dashboard/%s' % get_dashboard_id_by_uid(uid))


# Folder ----------------->
def list_folders():
    return get('folders')


def add_folder(uid, title=""):
    if not CREATE_FOLDERS:
        return
    if title == "":
        title = uid.upper()
    post('folders', {"uid": uid, "title": title})
    return put('folders/%s' % uid, {"title": title, "overwrite": True})


def del_folder(uid):
    try:
        return delete('folders/%s' % uid)
    except:
        return {}


# Datasource ----------------->
def del_datasource_by_name(name):
    return delete('datasources/name/%s' % name)


def get_datasource_id_by_name(name):
    return get('datasources/id/%s' % name).get('id')


def create_datasource(ds):
    return post('datasources', ds)

def update_datasource(uid, ds):
    return put('datasources/uid/%s'% uid, ds)


def ds_query(dsID, query):
    return post('ds/query', {
        "queries": [
            {
                "refId": "A",
                "datasourceId": dsID,
                "rawSql": query,
                "format": "table"
            }
        ]
    })


def ds_query_by_name(name, query):
    dsID = get('datasources/id/%s' % name).get('id')
    ds_query(dsID, query)


# Preference ----------------->
def update_org_preference(home="pigsty", theme="light"):
    home_id = get_dashboard_id_by_uid(home)
    put('org/preferences', {
        "theme": theme,
        "homeDashboardId": home_id
    })


def update_user_preference(home="pigsty", theme="light"):
    home_id = get_dashboard_id_by_uid(home)
    put('user/preferences', {
        "theme": theme,
        "homeDashboardId": home_id
    })


# Organization ----------------->
def update_orgname(id, new_name):
    return put('orgs/%s' % id, {"name": new_name})


##########################################
# process dashboard
##########################################

def dashboard_raw(d):
    """extract raw definition of dashboard"""
    raw = d["dashboard"]
    if "id" in raw and raw["id"] is not None:
        raw["id"] = None
    if "templating" in raw and "list" in raw["templating"]:
        i = 0
        for item in raw["templating"]["list"]:
            if "current" in item:
                raw["templating"]["list"][i]["current"] = {}
            i = i + 1
    return raw


DOCS_SERIES = '${pigsty_docs_version}'
BACKUP_DOCS = 'https://doc.pigsty.io/' + DOCS_SERIES + '/docs/pgsql/backup/'


def home_version(dashboard):
    variables = {v.get('name'): v for v in (dashboard.get('templating') or {}).get('list') or []}
    release = variables.get('version', {})
    query = release.get('query')
    if not isinstance(query, str) or release.get('type') not in ('constant', 'custom'):
        return None
    if DOCS_SERIES in query:
        series = variables.get('pigsty_docs_version', {}).get('query')
        return query.replace(DOCS_SERIES, series) if isinstance(series, str) and series else None
    return query


def pigsty_version(dashboard_dir, use_installed=False):
    """Prefer an explicit release or the inventory over an installed or bundled dashboard."""
    version = os.environ.get('PIGSTY_VERSION')
    if version:
        return version
    marker = os.path.join(dashboard_dir, '.pigsty-version')
    if os.path.isfile(marker):
        with open(marker) as src:
            version = src.read().strip()
            if version:
                return version
    if use_installed:
        version = home_version(get_dashboard('pigsty').get('dashboard') or {})
        if version:
            return version
    home = os.path.join(dashboard_dir, 'pigsty.json')
    if os.path.isfile(home):
        return home_version(load_dashboard(home))
    return None


def module_doc_links(links, edition, previous_edition):
    with open(os.path.join(os.path.dirname(__file__), '.doc-modules.json')) as src:
        modules = json.load(src)

    def titles_at(release):
        series = '%d.%d' % release
        return ['Module: ' + m['name'].upper() for m in modules
                if release >= tuple(map(int, m['since'].split('.'))) and series not in m.get('except', [])]

    titles = titles_at(edition)
    previous = {link.get('title'): link for link in links}
    # An export from an older edition may never have contained the newer modules.
    if previous_edition and [link.get('title') for link in links] == titles_at(previous_edition):
        return [previous.get(title) or {
            'targetBlank': True, 'title': title,
            'url': 'https://doc.pigsty.io/' + DOCS_SERIES + '/docs/' + title.split()[-1].lower() + '/'
        } for title in titles]
    # Preserve custom links, their settings and ordering.
    missing = {'MODULE: ' + m['name'].upper() for m in modules} - {title.upper() for title in titles}
    return [link for link in links if link.get('title', '').upper() not in missing]


def configure_pitr_links(dashboard, edition):
    # Before 3.6 the backup chapter contained the restore guide. 3.6/3.7 used shorter anchors.
    chapter = BACKUP_DOCS + 'restore/' if edition >= (3, 6) else BACKUP_DOCS
    links = list(dashboard.get('links', []))
    for panel in dashboard.get('panels', []):
        if panel.get('id') != 194:
            continue
        links.extend(panel.get('links', []))
        content = (panel.get('options') or {}).get('content')
        if not isinstance(content, str):
            continue
        for label, target in [('pg_create_restore_point', 'name'), ('timeline', 'lsn')]:
            anchor = ''
            if edition >= (3, 6):
                anchor = ('#recover-by-' if edition >= (4, 0) else '#by-') + target
            prefix = '[`' + label + '`]('
            for suffix in ['', 'restore/#by-' + target, 'restore/#recover-by-' + target]:
                content = content.replace(prefix + BACKUP_DOCS + suffix + ')', prefix + chapter + anchor + ')')
        panel['options']['content'] = content
    for link in links:
        if link.get('title') in ('PITR Docs', 'Pigsty Docs: PITR') and link.get('url') in (BACKUP_DOCS, BACKUP_DOCS + 'restore/'):
            link['url'] = chapter


def load_dashboard(path, version=None):
    with open(path) as src:
        dashboard = json.load(src)
    release = re.fullmatch(r'v?(\d+\.\d+)(.*)', version) if version else None
    if release:
        series, suffix = release.groups()
        edition = tuple(map(int, series.split('.')))
        previous_edition = None
        templating = dashboard.get('templating') or {}
        for var in templating.get('list') or []:
            old_query = var.get('query')
            if var.get('name') == 'pigsty_docs_version' and var.get('type') == 'constant':
                if isinstance(old_query, str) and re.fullmatch(r'v\d+\.\d+', old_query):
                    previous_edition = tuple(map(int, old_query[1:].split('.')))
                var['query'] = 'v' + series
            elif var.get('name') == 'version' and dashboard.get('uid') == 'pigsty':
                if var.get('type') == 'custom':
                    var['query'] = DOCS_SERIES + suffix
                elif var.get('type') == 'constant':  # older home dashboards
                    var['query'] = version
            if var.get('query') != old_query:
                var['current'] = {}
                if 'options' in var:
                    var['options'] = []
        if dashboard.get('uid') == 'pigsty':
            for panel in dashboard.get('panels', []):
                if panel.get('id') == 22 and 'links' in panel:
                    panel['links'] = module_doc_links(panel['links'], edition, previous_edition)
        elif dashboard.get('uid') == 'pgsql-pitr':
            configure_pitr_links(dashboard, edition)
    return dashboard

# json serializer: use compact_json if available, fallback to standard json
try:
    from compact_json import Formatter
    _formatter = Formatter()
    _formatter.max_inline_length = 400
    _formatter.max_inline_complexity = 10
    _formatter.max_compact_list_complexity = 10
    _formatter.indent_spaces = 2
    _formatter.nested_bracket_padding = False
    _formatter.simple_bracket_padding = False
    _formatter.colon_padding = False
    _formatter.comma_padding = False
    def dump_json(data, file):
        file.write(_formatter.serialize(data))
except:
    def dump_json(data, file):
        json.dump(data, file, indent=1, separators=(',', ':'), sort_keys=True)

def dump_dashboard_to_file(d, path):
    with open(path, 'w') as dst:
        if is_dashboard_v2(d):
            raw = dashboard_v2_raw(d)
        else:
            raw = dashboard_raw(d)
            raw["version"] = 1
            raw["author"] = "Ruohang Feng (rh@vonng.com)"
            raw["license"] = "https://pigsty.io/docs/about/license/"
        dump_json(raw, dst)
        #json.dump(raw, dst, indent=1, separators=(',', ':'), sort_keys=True)


def dump_dashboard(d, home):
    db_uid = d["dashboard"]["uid"]
    dir_uid = d["meta"].get("folderUid")
    if dir_uid is None or dir_uid == "":
        dir_uid = '.'
    p = os.path.join(home, dir_uid, db_uid + '.json')
    with open(p, 'w') as dst:
        dump_json(dashboard_raw(d), dst)


##########################################
# business logic
##########################################


def init_all(dashboard_dir):
    """Initialize Grafana with dashboards, folders and home preferences."""
    version = pigsty_version(dashboard_dir, use_installed=True)
    update_orgname(1, 'Pigsty')  # update default org name
    # add_folder("pgsql", "PGSQL")  # create dashboard folders
    # add_folder("pgcat", "PGCAT")
    # add_folder("pglog", "PGLOG")

    # load home dashboards
    folders = []
    for f in list_dashboard_dir(dashboard_dir):
        abs_path = os.path.join(dashboard_dir, f)
        if os.path.isfile(abs_path) and f.endswith('.json')  and not f.startswith('.'):
            print("init dashboard : %s" % f)
            add_dashboard(load_dashboard(abs_path, version))
        if os.path.isdir(abs_path):
            folders.append((f, abs_path))  # folder name, abs path

    home_uid = "pigsty"
    star_dashboard_by_uid(home_uid)  # home dashboards will be loaded above if exists
    update_org_preference(home_uid, "light")
    update_user_preference(home_uid, "light")

    # load other second-layer dashboards
    for folder_name, folder_path in folders:
        print("init folder %s" % folder_name)
        add_folder(folder_name, folder_name.upper())

        for f in list_dashboard_dir(folder_path):
            abs_path = os.path.join(dashboard_dir, folder_name, f)
            if os.path.isfile(abs_path) and f.endswith('.json') and not f.startswith('.'):
                print("init dashboard: %s / %s" % (folder_name, f))
                add_dashboard(load_dashboard(abs_path, version), folder_name)


def load_all(dashboard_dir):
    """load dashboards and folders"""
    version = pigsty_version(dashboard_dir, use_installed=True)
    folders = []
    for f in list_dashboard_dir(dashboard_dir):
        abs_path = os.path.join(dashboard_dir, f)
        if os.path.isfile(abs_path) and f.endswith('.json') and not f.startswith('.'):
            print("load dashboard : %s" % f)
            add_dashboard(load_dashboard(abs_path, version))
        if os.path.isdir(abs_path):
            folders.append((f, abs_path))  # folder name, abs path

    for folder_name, folder_path in folders:
        print("add folder %s" % folder_name)
        add_folder(folder_name, folder_name.upper())

        for f in list_dashboard_dir(folder_path):
            abs_path = os.path.join(dashboard_dir, folder_name, f)
            if os.path.isfile(abs_path) and f.endswith('.json') and not f.startswith('.'):
                print("load dashboard: %s / %s" % (folder_name, f))
                add_dashboard(load_dashboard(abs_path, version), folder_name)


def dump_all(dashboard_dir):
    """dump dashboard to specific dir with fhs"""
    if not os.path.exists(dashboard_dir):
        print("dump: create dashboard dir %s" % dashboard_dir)
        os.mkdir(dashboard_dir)
    dbmeta = list_dashboards()
    folders = set([i.get('folderUid') for i in dbmeta if 'folderUid' in i and i.get('type') != 'dash-folder' and not is_ignored_dir(i.get('folderUid'))])
    dashdbs = [(i.get('uid'), i.get('folderUid', '.')) for i in dbmeta if i.get('type') != 'dash-folder' and not is_ignored_dir(i.get('folderUid', '.'))]
    for d in folders:
        abs_path = os.path.join(dashboard_dir, d)
        if os.path.isfile(abs_path):
            os.remove(abs_path)
        if not os.path.exists(abs_path):
            print("dump: %s / dir created" % d)
            os.mkdir(abs_path)
        print("dump: create dir %s" % d)

    for uid, folder in dashdbs:
        dbpath = os.path.join(dashboard_dir, folder, uid + '.json')
        if folder == "." or not folder:
            dbpath = os.path.join(dashboard_dir, uid + '.json')
        print("dump: %s / %s  \t ---> %s" % (folder, uid, dbpath))
        prefer_v2 = os.path.isfile(dbpath) and is_dashboard_v2(load_dashboard(dbpath))
        dump_dashboard_to_file(get_dashboard_v2(uid) if prefer_v2 else get_dashboard(uid), dbpath)


def clean_all():
    dbmeta = list_dashboards()
    folders = set([i.get('folderUid') for i in dbmeta if 'folderUid' in i and i.get('type') != 'dash-folder'])
    dashdbs = [(i.get('uid'), i.get('folderUid', '.')) for i in dbmeta if
               i.get('type') != 'dash-folder']
    for d, f in dashdbs:
        print("clean: dashboard %s" % d)
        del_dashboard(d)
    for f in folders:
        print("clean: folder %s" % f)
        del_folder(f)

def add_default_datasource():
    for k, v in DEFAULT_DATASOURCES.items():
        print("init: data source %s" % k)
        create_datasource(v)
        update_datasource(k, v)


def usage():
    print("""
    grafana.py [init|load|dump|render|clean]
                init [dashboard_dir=.]  # provisioning grafana
                load [dashboard_dir=.]  # load folders & dashboards 
                dump [dashboard_dir=.]  # dump folders & dashboards
                render <dashboard.json> # write a versioned dashboard to stdout for direct import
                ds                      # init data sources
                clean                   # clean folders & dashboards
    """)


if __name__ == '__main__':
    if len(sys.argv) <= 1:
        usage()
        exit(1)

    action = sys.argv[1]
    dashboard_dir_path = None
    if len(sys.argv) > 2:
        dashboard_dir_path = sys.argv[2]
    else:
        dashboard_dir_path = '.'

    if action == 'render':
        path = os.path.abspath(dashboard_dir_path)
        if not os.path.isfile(path):
            sys.exit('render requires a dashboard JSON file')
        folder = os.path.dirname(path)
        if not any(os.path.isfile(os.path.join(folder, f)) for f in ('.pigsty-version', 'pigsty.json')):
            folder = os.path.dirname(folder)
        json.dump(load_dashboard(path, pigsty_version(folder)), sys.stdout, indent=2, ensure_ascii=False)
        print()
        sys.exit(0)

    print("Grafana API: %s:****** @ %s" % (USERNAME, ENDPOINT))

    if action == 'clean':
        print("clean all dashboards and folders")
        clean_all()
        exit(0)

    if not (os.path.exists(dashboard_dir_path) and os.path.isdir(dashboard_dir_path)):
        print("not exists : dashboard dir %s " % dashboard_dir_path)
        exit(2)

    if action == 'init':
        # add_default_datasource()
        init_all(dashboard_dir_path)
    elif action == 'load':
        load_all(dashboard_dir_path)
    elif action == 'dump':
        dump_all(dashboard_dir_path)
    elif action == 'ds':
        add_default_datasource()
    else:
        usage()
        exit(3)
