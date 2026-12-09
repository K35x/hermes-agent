"""Invariants for the authoritative project-tree builder (tui_gateway.project_tree).

These assert structural contracts (worktree folding, kanban collapse, lane id
scheme, membership union) rather than snapshots, so routine data changes don't
break them.
"""

from __future__ import annotations

from tui_gateway import project_tree as pt

_SID = 0


def _session(cwd, *, branch="", repo_root="", **over):
    global _SID
    _SID += 1
    row = {
        "id": f"s{_SID}",
        "cwd": cwd,
        "git_branch": branch,
        "git_repo_root": repo_root,
        "started_at": 1000,
        "last_active": 1000,
        "title": None,
        "preview": None,
        "source": "cli",
    }
    row.update(over)
    return row


def _project(pid, name, folders, **over):
    row = {
        "id": pid,
        "name": name,
        "primary_path": folders[0] if folders else None,
        "archived": False,
        "folders": [{"path": p, "is_primary": i == 0} for i, p in enumerate(folders)],
    }
    row.update(over)
    return row


def _resolver(mapping):
    """Build a resolve() from {cwd: (repo_root, worktree_root)}."""

    def resolve(cwd):
        hit = mapping.get(cwd)
        if not hit:
            return None
        return {"repo_root": hit[0], "worktree_root": hit[1]}

    return resolve


def _lane_ids(project):
    return [g["id"] for repo in project["repos"] for g in repo["groups"]]


def _home(tree):
    """The Home bucket, or None when nothing was left unplaced."""
    return next((p for p in tree["projects"] if p["id"] == pt.NO_PROJECT_ID), None)


def _home_session_ids(tree):
    home = _home(tree)
    return [s["id"] for s in _sessions_of(home)] if home else []


def _sessions_of(project):
    return [s for repo in project["repos"] for g in repo["groups"] for s in g["sessions"]]


def _real_project_ids(tree):
    """Project ids excluding the Home bucket (which is always present when any
    session went unplaced, so asserting on it in every test would be noise)."""
    return [p["id"] for p in tree["projects"] if p["id"] != pt.NO_PROJECT_ID]


# ---------------------------------------------------------------------------


def test_main_checkout_groups_by_recorded_branch_with_stable_lane_ids():
    resolve = _resolver({"/repo": ("/repo", "/repo")})
    sessions = [
        _session("/repo", branch="main"),
        _session("/repo", branch="feature"),
    ]

    tree = pt.build_tree([], sessions, [], resolve, hydrate=True)
    project = next(p for p in tree["projects"] if p["id"] == "/repo")

    assert project["isAuto"] is True
    assert _lane_ids(project) == ["/repo::branch::main", "/repo::branch::feature"]
    # Trunk sorts ahead of the feature branch; both live in the main checkout.
    assert [g["label"] for repo in project["repos"] for g in repo["groups"]] == ["main", "feature"]
    assert all(g["isMain"] for repo in project["repos"] for g in repo["groups"])


def test_linked_worktrees_fold_under_their_common_repo_root():
    # The linked worktree's own toplevel is /elsewhere/wt, but its COMMON root is
    # /repo, so it must group under /repo (not as a separate project).
    resolve = _resolver(
        {
            "/repo": ("/repo", "/repo"),
            "/elsewhere/wt": ("/repo", "/elsewhere/wt"),
        }
    )
    sessions = [
        _session("/repo", branch="main"),
        _session("/elsewhere/wt", branch="feature"),
    ]

    tree = pt.build_tree([], sessions, [], resolve, hydrate=True)

    assert [p["id"] for p in tree["projects"]] == ["/repo"]
    project = tree["projects"][0]
    assert project["repos"][0]["id"] == "/repo"
    lane_ids = _lane_ids(project)
    assert "/repo::branch::main" in lane_ids
    # Linked worktree lane is keyed by the worktree path and is not main.
    linked = next(g for repo in project["repos"] for g in repo["groups"] if not g["isMain"])
    assert linked["id"] == "/elsewhere/wt"
    assert linked["path"] == "/elsewhere/wt"


def test_overview_orders_lanes_by_recency_not_alphabetically():
    # Two linked-worktree lanes under one common repo root whose ALPHABETICAL
    # order (wt-aaa, wt-zzz) is the OPPOSITE of their activity order (wt-zzz is
    # the more recently active). The overview (hydrate=False) empties lane
    # session arrays for payload slimness — but the lane sort must still run on
    # real recency, matching the drill-in (hydrate=True) order, not collapse to
    # alphabetical because the rows were dropped before sorting.
    resolve = _resolver(
        {
            "/repo": ("/repo", "/repo"),
            "/wt-aaa": ("/repo", "/wt-aaa"),
            "/wt-zzz": ("/repo", "/wt-zzz"),
        }
    )
    sessions = [
        _session("/repo", branch="main", last_active=5000),
        _session("/wt-aaa", last_active=1000),  # alphabetically first, older
        _session("/wt-zzz", last_active=9000),  # alphabetically last, newer
    ]

    def _non_trunk_labels(hydrate):
        tree = pt.build_tree([], sessions, [], resolve, hydrate=hydrate)
        project = tree["projects"][0]
        return [
            g["label"]
            for repo in project["repos"]
            for g in repo["groups"]
            if not g["isMain"]
        ]

    # Overview path: recency order (newer first), NOT alphabetical.
    assert _non_trunk_labels(hydrate=False) == ["wt-zzz", "wt-aaa"]
    # Drill-in path already sorts by recency — the two paths must agree.
    assert _non_trunk_labels(hydrate=True) == ["wt-zzz", "wt-aaa"]


def test_equivalent_windows_spellings_derive_one_lane_key():
    """Lane identity must collapse separator/trailing-slash variants (#62165)."""
    a = pt._place_by_heuristic("C:/work/notes")
    b = pt._place_by_heuristic("C:\\work\\notes\\")
    assert a is not None and b is not None
    assert pt._lane_key(a["lane_key"]) == pt._lane_key(b["lane_key"])


def test_cwdless_session_with_repo_root_stays_in_its_explicit_project():
    """A row with an empty cwd but a persisted git_repo_root belongs to the project owning
    that root, not Home (#77591). Home keeps only rows with neither anchor, matching the
    renderer's ``isDetachedSession``."""
    project = _project("p_app", "App", ["/www/app"])
    owned = _session(None, repo_root="/www/app", branch="main")
    detached = _session(None)

    tree = pt.build_tree([project], [owned, detached], [], resolve=lambda _cwd: None, hydrate=True)

    explicit = next(p for p in tree["projects"] if p["id"] == "p_app")
    assert owned["id"] in explicit["sessionIds"]
    assert owned["id"] in [s["id"] for s in _sessions_of(explicit)]
    assert _home_session_ids(tree) == [detached["id"]]


def test_explicit_project_id_owns_pathless_sessions_and_beats_folder_inference():
    """Explicit ``sessions.project_id`` claims pathless sessions (cwd=None) and overrides folder matching."""
    bundles = _project("p_bundles", "Bundles", [])
    repo_proj = _project("p_repo", "Repo", ["/www/repo"])
    resolve = _resolver({"/www/repo": ("/www/repo", "/www/repo")})

    pathless_chat = {**_session(None), "project_id": "p_bundles"}
    reassigned_repo_chat = {**_session("/www/repo", branch="main"), "project_id": "p_bundles"}
    inferred_repo_chat = {**_session("/www/repo", branch="main"), "project_id": None}

    tree = pt.build_tree(
        [bundles, repo_proj],
        [pathless_chat, reassigned_repo_chat, inferred_repo_chat],
        [],
        resolve,
        hydrate=True,
    )

    bundles_node = next(p for p in tree["projects"] if p["id"] == "p_bundles")
    repo_node = next(p for p in tree["projects"] if p["id"] == "p_repo")
    assert set(bundles_node["sessionIds"]) == {pathless_chat["id"], reassigned_repo_chat["id"]}
    # Pathless sessions must survive hydration in _build_repos(include_unplaced=True).
    assert set(s["id"] for s in _sessions_of(bundles_node)) == {pathless_chat["id"], reassigned_repo_chat["id"]}
    assert bundles_node["sessionCount"] == 2
    assert repo_node["sessionIds"] == [inferred_repo_chat["id"]]
    assert _home_session_ids(tree) == []


def test_detached_project_id_bypasses_folder_and_auto_buckets():
    """Explicit ``project_id == ""`` pins the session loose in Home, bypassing both _FolderIndex and _auto_buckets."""
    repo_proj = _project("p_repo", "Repo", ["/www/repo"])
    resolve = _resolver({
        "/www/repo": ("/www/repo", "/www/repo"),
        "/www/other": ("/www/other", "/www/other"),
    })

    detached_explicit = {**_session("/www/repo", branch="main"), "project_id": ""}
    detached_auto = {**_session("/www/other", branch="main"), "project_id": ""}
    normal_auto = {**_session("/www/other", branch="main"), "project_id": None}

    tree = pt.build_tree([repo_proj], [detached_explicit, detached_auto, normal_auto], [], resolve, hydrate=True)

    repo_node = next(p for p in tree["projects"] if p["id"] == "p_repo")
    auto_node = next(p for p in tree["projects"] if p["id"] == "/www/other" and p["isAuto"])
    assert repo_node["sessionIds"] == []
    assert auto_node["sessionIds"] == [normal_auto["id"]]
    assert set(_home_session_ids(tree)) == {detached_explicit["id"], detached_auto["id"]}


def test_archived_unarchived_and_deleted_project_id_fallback():
    """An explicit ``project_id`` pointing to an archived or deleted project falls back to active folder
    inference (then auto, then Home), and unarchiving restores explicit ownership seamlessly."""
    bundles = _project("p_bundles", "Bundles", [])
    repo_proj = _project("p_repo", "Repo", ["/www/repo"])
    resolve = _resolver({"/www/repo": ("/www/repo", "/www/repo")})

    repo_filed_in_bundles = {**_session("/www/repo", branch="main"), "project_id": "p_bundles"}
    cwdless_filed_in_bundles = {**_session(None), "project_id": "p_bundles"}
    sessions = [repo_filed_in_bundles, cwdless_filed_in_bundles]

    # 1. Active: both belong to Bundles.
    tree_active = pt.build_tree([bundles, repo_proj], sessions, [], resolve, hydrate=True)
    assert set(next(p for p in tree_active["projects"] if p["id"] == "p_bundles")["sessionIds"]) == {
        repo_filed_in_bundles["id"],
        cwdless_filed_in_bundles["id"],
    }

    # 2. Archived: repo session falls back to active Repo folder; cwdless session falls back to Home.
    bundles_archived = {**bundles, "archived": True}
    tree_archived = pt.build_tree([bundles_archived, repo_proj], sessions, [], resolve, hydrate=True)
    assert not any(p["id"] == "p_bundles" for p in tree_archived["projects"])
    assert next(p for p in tree_archived["projects"] if p["id"] == "p_repo")["sessionIds"] == [
        repo_filed_in_bundles["id"]
    ]
    assert _home_session_ids(tree_archived) == [cwdless_filed_in_bundles["id"]]

    # 3. Unarchived: explicit project_id was retained, so both return to Bundles automatically.
    tree_restored = pt.build_tree([bundles, repo_proj], sessions, [], resolve, hydrate=True)
    assert set(next(p for p in tree_restored["projects"] if p["id"] == "p_bundles")["sessionIds"]) == {
        repo_filed_in_bundles["id"],
        cwdless_filed_in_bundles["id"],
    }

    # 4. Deleted (absent from projects list): same fallback as archived.
    tree_deleted = pt.build_tree([repo_proj], sessions, [], resolve, hydrate=True)
    assert next(p for p in tree_deleted["projects"] if p["id"] == "p_repo")["sessionIds"] == [
        repo_filed_in_bundles["id"]
    ]
    assert _home_session_ids(tree_deleted) == [cwdless_filed_in_bundles["id"]]


def _placement_mix():
    resolve = _resolver({
        "/www/app": ("/www/app", "/www/app"),
        "/www/app-feature": ("/www/app", "/www/app-feature"),
        "/repo/.worktrees/t_aaaaaaaa": ("/repo", "/repo/.worktrees/t_aaaaaaaa"),
    })
    project = _project("p_app", "App", ["/www/app"])
    # One unresolvable cwd, two persisted roots in the same project: the root decides the repo.
    multi = _project("p_multi", "Multi", ["/x/one", "/x/two"])
    sessions = []
    for i in range(3):
        sessions += [
            _session("/www/app", branch="main", last_active=1000 + i),
            _session("/www/app", branch="dev", last_active=1100 + i),
            _session("/www/app-feature", branch="feature", last_active=1200 + i),
            _session("/www/app-old-sub/deep", last_active=1300 + i),  # a deleted worktree's subdir
            _session("/home/me/notes-v2", last_active=1400 + i),  # live non-git folder
            _session("/repo/.worktrees/t_aaaaaaaa", last_active=1500 + i),
            _session(None, repo_root="/www/app", branch="main", last_active=1600 + i),
            _session(None, last_active=1700 + i),
            _session("/gone/ws", repo_root="/x/one", branch="main", last_active=1800 + i),
            _session("/gone/ws", repo_root="/x/two", branch="main", last_active=1900 + i),
        ]
    return [project, multi], sessions, resolve


def test_placement_memo_keeps_the_tree_identical(monkeypatch):
    projects, sessions, resolve = _placement_mix()
    for hydrate in (False, True):
        memoized = pt.build_tree(projects, sessions, [], resolve, hydrate=hydrate)
        with monkeypatch.context() as m:
            m.setattr(pt, "_placement_memo", lambda r: lambda session: pt._place_session(session, r))
            per_row = pt.build_tree(projects, sessions, [], resolve, hydrate=hydrate)
        assert memoized == per_row


def test_rows_sharing_a_placement_key_are_placed_once_per_pass(monkeypatch):
    projects, sessions, resolve = _placement_mix()
    probes = []
    real = pt._probe_sibling_worktree
    monkeypatch.setattr(pt, "_probe_sibling_worktree", lambda cwd, r: probes.append(cwd) or real(cwd, r))
    pt.build_tree(projects, sessions, [], resolve, hydrate=True)
    # Three rows per unresolvable cwd; the auto-bucket pass and that bucket's lane pass each
    # walk it once, instead of once per row.
    assert sorted(probes) == ["/home/me/notes-v2"] * 2 + ["/www/app-old-sub/deep"] * 2
