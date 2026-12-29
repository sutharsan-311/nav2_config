# Copyright 2025-2026 Sutharsan
# SPDX-License-Identifier: Apache-2.0

"""Tests for nav2_params.json schema loading and correctness."""

import json
import math
import os
import re
import sys
from pathlib import Path

import pytest

# Allow importing from the source tree without colcon install
SRC_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(SRC_ROOT))

from nav2_config.types.params import Nav2ParamDef, ParamRange, load_schema

SCHEMA_PATH = SRC_ROOT / "nav2_config" / "schema" / "nav2_params.json"
PLUGINS_PATH = SRC_ROOT / "nav2_config" / "schema" / "plugins.json"

VALID_TYPES = {"double", "int", "bool", "string", "string_array", "double_array", "int_array"}
KNOWN_NODES = {
    "controller_server",
    "planner_server",
    "amcl",
    "bt_navigator",
    "local_costmap",
    "global_costmap",
    "smoother_server",
    "velocity_smoother",
    "behavior_server",
    "waypoint_follower",
    "map_server",
    "map_saver",
    "collision_monitor",
    "collision_detector",
    "docking_server",
    "following_server",
    "loopback_simulator",
    "route_server",
    "keepout_costmap_filter_info_server",
    "speed_costmap_filter_info_server",
    "keepout_filter_mask_server",
    "speed_filter_mask_server",
}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def raw_params() -> list[dict]:
    """Load raw JSON before parsing so we can test the JSON itself."""
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def parsed_params() -> list[Nav2ParamDef]:
    """Load and parse the schema via the public API."""
    # Override ament lookup to use the source tree during testing
    os.environ.setdefault("_NAV2_CONFIG_TEST", "1")
    return load_schema()


@pytest.fixture(scope="module")
def raw_plugins() -> dict:
    with open(PLUGINS_PATH, encoding="utf-8") as f:
        return json.load(f)


# ---------------------------------------------------------------------------
# Schema file structure
# ---------------------------------------------------------------------------


def test_schema_file_exists():
    assert SCHEMA_PATH.exists(), f"nav2_params.json not found at {SCHEMA_PATH}"


def test_schema_is_valid_json(raw_params):
    assert isinstance(raw_params, list), "nav2_params.json must be a JSON array"


def test_schema_minimum_param_count(raw_params):
    count = len(raw_params)
    assert count >= 150, f"Expected >= 150 parameters, found {count}"


def test_plugins_file_exists():
    assert PLUGINS_PATH.exists(), f"plugins.json not found at {PLUGINS_PATH}"


# ---------------------------------------------------------------------------
# Per-entry required fields
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_required_fields_present(entry: dict):
    required = {"node", "param", "type", "default", "description"}
    missing = required - entry.keys()
    assert not missing, f"Missing fields {missing} in entry {entry.get('param')}"


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_type_is_valid(entry: dict):
    assert entry["type"] in VALID_TYPES, (
        f"Param '{entry['param']}' has unknown type '{entry['type']}'. "
        f"Valid types: {VALID_TYPES}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_node_is_known(entry: dict):
    assert entry["node"] in KNOWN_NODES, (
        f"Param '{entry['param']}' references unknown node '{entry['node']}'. "
        f"Known nodes: {KNOWN_NODES}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_param_name_is_valid_ros2_identifier(entry: dict):
    """``param`` (and any explicit ``ros2_name``) must be a well-formed ROS 2
    parameter name: a non-empty string of dot-separated identifier characters
    with no whitespace.

    A ROS 2 parameter name is one or more identifier segments drawn from
    ``[A-Za-z0-9_]`` joined by single dots — it never contains spaces, and
    never has a leading/trailing dot or an empty segment. The effective
    live-lookup key
    is ``ros2_name or param`` (``Nav2ParamDef.__post_init__``), and
    ``param_client.fetch_node_params`` binds schema entries to running values by
    testing that key for membership in the node's reported names
    (``d.ros2_name in existing_names``, param_client.py). A stray leading/trailing
    space or an interior space — the kind of copy-paste slip
    ``test_required_fields_present`` (presence only) and the uniqueness guards
    cannot catch — would silently fail that set membership, so the param would
    never bind and would always render as its schema default. This guards the
    *shape* of the name so every entry stays bindable.
    """
    # Anchored, per-segment pattern: one or more identifier segments
    # ([A-Za-z0-9_]+) joined by single dots, with no leading/trailing dot and
    # no empty segment. A flat character class like ``^[A-Za-z0-9_.]+$`` would
    # also accept malformed names such as ``controller.`` (trailing dot),
    # ``.foo`` (leading dot) or ``a..b`` (empty segment) — none of which is a
    # valid ROS 2 parameter name, and each would fail the same
    # ``ros2_name in existing_names`` set membership in
    # ``param_client.fetch_node_params`` that the whitespace slip does, so the
    # param would never bind to its live value. This narrows the check to the
    # real dotted-identifier grammar.
    name_re = re.compile(r"^[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*$")
    param = entry.get("param")
    assert isinstance(param, str) and param.strip(), (
        f"Param name must be a non-empty string, got {param!r}"
    )
    assert name_re.match(param), (
        f"Param '{param}' is not a valid ROS 2 parameter name "
        f"(expected dot-separated [A-Za-z0-9_] segments, no whitespace, "
        f"no leading/trailing dot, no empty segment)"
    )
    ros2_name = entry.get("ros2_name")
    if ros2_name is not None:
        assert isinstance(ros2_name, str) and name_re.match(ros2_name), (
            f"Param '{param}' has an ros2_name that is not a valid ROS 2 "
            f"parameter name: {ros2_name!r}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_description_is_non_empty(entry: dict):
    assert entry.get("description", "").strip(), (
        f"Param '{entry['param']}' has an empty description"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_hot_reload_is_bool(entry: dict):
    assert "hot_reload" in entry, f"Param '{entry['param']}' missing hot_reload field"
    assert isinstance(entry["hot_reload"], bool), (
        f"Param '{entry['param']}' hot_reload must be bool, got {type(entry['hot_reload'])}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_impact_is_non_empty(entry: dict):
    """Every param must ship a genuine tuning 'impact' note — it is the schema's core value."""
    assert (entry.get("impact") or "").strip(), (
        f"Param '{entry['param']}' has an empty impact note"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_impact_differs_from_description(entry: dict):
    """The tuning ``impact`` note must not merely restate the ``description``.

    ``description`` answers *what the param is*; ``impact`` answers *what happens
    when you change it* — the tuning trade-off that is the whole reason this
    schema exists over the raw Nav2 docs. Both surface in the GUI as separate
    fields, so an entry whose ``impact`` is a verbatim copy of its ``description``
    ships an empty-of-value tuning note that ``test_impact_is_non_empty`` cannot
    catch (a non-blank copy passes that check). Comparison is on the stripped,
    case-folded text so a whitespace/casing-only difference still counts as a
    duplicate. Keep the two fields genuinely distinct.
    """
    description = (entry.get("description") or "").strip().casefold()
    impact = (entry.get("impact") or "").strip().casefold()
    assert impact != description, (
        f"Param '{entry['param']}' has an impact note identical to its "
        f"description; impact must describe the tuning trade-off, not restate "
        f"what the param is"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_prose_fields_end_with_terminal_punctuation(entry: dict):
    """``description`` and ``impact`` must read as complete sentences.

    Both fields render as prose in the GUI details pane, and every entry in the
    schema today ends them with sentence-terminating punctuation. A field that
    stops mid-sentence usually signals a truncated or accidentally clipped note
    (e.g. a trailing clause dropped during editing) — a class of defect that the
    non-empty and differs-from-description guards cannot catch. Accept the common
    terminators plus a closing bracket/quote/percent that legitimately ends a
    clause (e.g. "...within [0, 1].", "...set to 100%").
    """
    terminators = (".", "!", "?", ")", "]", '"', "%")
    for field_name in ("description", "impact"):
        text = (entry.get(field_name) or "").strip()
        if not text:
            continue  # emptiness is caught by the dedicated non-empty guards
        assert text.endswith(terminators), (
            f"Param '{entry['param']}' {field_name} does not end with terminal "
            f"punctuation (looks truncated): ...{text[-40:]!r}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_prose_fields_have_no_surrounding_whitespace(entry: dict):
    """``description`` and ``impact`` must carry no leading/trailing whitespace.

    Both fields render as prose in the GUI details pane, so stray padding prints
    as a blank gap before/after the text. More importantly, the surrounding
    guards all ``.strip()`` the value before inspecting it — ``test_impact_is_non_empty``,
    ``test_impact_differs_from_description`` and
    ``test_prose_fields_end_with_terminal_punctuation`` would each silently accept
    a note like ``"...wider horizon.  "`` whose trailing whitespace hides the real
    end of the sentence (and would let a genuinely truncated note masquerade as
    terminated once the clipped tail happens to be whitespace). This mirrors
    ``test_unit_has_no_surrounding_whitespace`` for the prose fields: require the
    stored text to equal its stripped form so what the schema ships is exactly
    what renders. Emptiness itself is left to the dedicated non-empty guards.
    """
    for field_name in ("description", "impact"):
        text = entry.get(field_name)
        if not isinstance(text, str) or text == "":
            continue
        assert text == text.strip(), (
            f"Param '{entry['param']}' {field_name} has leading/trailing "
            f"whitespace; it renders verbatim in the GUI and would hide the real "
            f"sentence end from the stripping guards: ...{text[-40:]!r}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_plugin_specific_is_bool(entry: dict):
    assert isinstance(entry.get("plugin_specific"), bool), (
        f"Param '{entry['param']}' plugin_specific must be bool, "
        f"got {type(entry.get('plugin_specific')).__name__}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_plugin_field_consistency(entry: dict):
    """plugin_specific and plugin must agree: both set or both unset."""
    if entry.get("plugin_specific"):
        assert entry.get("plugin"), (
            f"Param '{entry['param']}' is plugin_specific but has no plugin name"
        )
    else:
        assert not entry.get("plugin"), (
            f"Param '{entry['param']}' names plugin '{entry.get('plugin')}' "
            f"but plugin_specific is false"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_plugin_name_has_no_surrounding_whitespace(entry: dict):
    """A ``plugin`` name, when present, must carry no leading/trailing whitespace.

    ``param_panel._CategorySection.apply_plugin_filter`` shows a plugin-specific
    row only when ``defn.plugin == plugin`` (param_panel.py) — an *exact* string
    comparison against the currently selected plugin. The selected value comes
    from the live node's reported plugin class, not from this field, so a padded
    schema value like ``"DWB "`` can never equal the trimmed selection ``"DWB"``:
    the row would be silently hidden whenever its own plugin is chosen, i.e. the
    param disappears from exactly the view where it belongs.
    ``test_plugin_field_consistency`` only checks that a plugin name is *truthy*
    when ``plugin_specific`` is set (``" DWB "`` passes), so it never catches the
    padding. This is the ``plugin`` mirror of
    ``test_tags_have_no_surrounding_whitespace`` and
    ``test_unit_has_no_surrounding_whitespace``: store the plugin name trimmed.
    """
    plugin = entry.get("plugin")
    if plugin is None:
        return  # absence is valid; consistency with plugin_specific is guarded elsewhere
    if not isinstance(plugin, str):
        return  # non-string plugin is caught by test_plugin_field_consistency's truthiness
    assert plugin == plugin.strip() and plugin.strip(), (
        f"Param '{entry['param']}' has plugin name {plugin!r} with leading/trailing "
        f"whitespace (or whitespace-only); apply_plugin_filter compares it with "
        f"'==' against the trimmed selected plugin, so any padding silently hides "
        f"the row from its own plugin view — store the trimmed form"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_unit_is_string(entry: dict):
    """unit must always be a string ('' for unitless params, never null/absent).

    Nav2ParamDef declares ``unit: str``; a JSON null slips through
    ``data.get("unit", "")`` as None and violates that contract downstream
    (e.g. param_row passes ``defn.unit`` on as a string).
    """
    assert "unit" in entry, f"Param '{entry['param']}' missing unit field (use \"\" for unitless)"
    assert isinstance(entry["unit"], str), (
        f"Param '{entry['param']}' unit must be a string, got {type(entry['unit']).__name__}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_compound_unit_only_on_array_type(entry: dict):
    """A comma-separated (compound) unit may only appear on an array-typed param.

    A few params take a fixed-length vector whose elements carry different units,
    so the schema encodes them as a per-element, comma-separated string — e.g.
    ``velocity_smoother.max_velocity`` is a ``double_array`` of ``[vx, vy, vtheta]``
    with unit ``"m/s, m/s, rad/s"``. The comma count mirrors the element count. On
    a scalar param a comma in the unit would be meaningless (a scalar has a single
    unit), so it almost certainly signals a typo or a type/unit mismatch. This
    guards that correspondence: if the unit lists multiple comma-separated parts,
    the declared type must be one of the ``*_array`` types.
    """
    unit = entry.get("unit", "")
    if isinstance(unit, str) and "," in unit:
        assert entry["type"] in ARRAY_ELEMENT_TYPE, (
            f"Param '{entry['param']}' has a compound unit {unit!r} but non-array "
            f"type {entry['type']!r}; comma-separated per-element units are only "
            f"valid on array types ({sorted(ARRAY_ELEMENT_TYPE)})"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_bool_param_has_no_unit(entry: dict):
    """A ``bool``-typed param must not carry a physical ``unit``.

    A boolean is a flag — it has no magnitude, so a unit like ``"s"`` or ``"m"``
    on a bool param is meaningless and almost certainly a copy-paste slip from a
    neighbouring numeric entry. The GUI renders the unit as a suffix label beside
    the input (param_row passes ``defn.unit`` through verbatim), so a stray unit
    would print next to a checkbox. ``test_compound_unit_only_on_array_type``
    guards the array side of the type/unit correspondence and
    ``test_unit_is_string`` guards the field's type; this guards the scalar-bool
    side, where *any* non-empty unit is wrong (unlike ``string`` params such as
    ``collision_monitor.points``, whose value legitimately encodes metres). The
    unit must be the empty string for every boolean flag.
    """
    if entry.get("type") != "bool":
        return
    unit = entry.get("unit", "")
    assert isinstance(unit, str) and not unit.strip(), (
        f"Param '{entry['param']}' is type bool but carries unit {unit!r}; a "
        f"boolean flag has no physical unit (use \"\")"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_unit_has_no_surrounding_whitespace(entry: dict):
    """A non-empty ``unit`` must carry no leading/trailing (or whitespace-only) padding.

    ``ParamSlider`` renders ``defn.unit`` verbatim into a QLabel of fixed width
    32px placed immediately after the spinbox (param_slider.py ``_build_ui``:
    ``unit_label = QLabel(unit); unit_label.setFixedWidth(32)``), and that label
    is created only ``if unit`` — so the label's content is the raw string with no
    trimming. A unit like ``" m"`` or ``"m "`` would therefore render misaligned
    inside that narrow fixed-width cell, and a *whitespace-only* unit such as
    ``"  "`` is truthy enough to spawn a blank label yet carries no information.
    The existing unit guards miss both cases: ``test_unit_is_string`` only checks
    the field's type, ``test_compound_unit_only_on_array_type`` only fires when a
    comma is present, and ``test_bool_param_has_no_unit`` only covers bool params
    (its ``not unit.strip()`` check would reject ``"  "`` for a bool but a numeric
    slider param slips through). Requiring ``unit == unit.strip()`` closes both the
    padding and the whitespace-only holes for every type at once. Use ``""`` for a
    unitless param.
    """
    unit = entry.get("unit", "")
    if not isinstance(unit, str) or unit == "":
        return  # type is guarded by test_unit_is_string; "" is the unitless form
    assert unit == unit.strip(), (
        f"Param '{entry['param']}' unit {unit!r} has leading/trailing whitespace "
        f"(or is whitespace-only); it renders verbatim in a fixed-width label, so "
        f"use the trimmed form (or \"\" if unitless)"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_compound_unit_segment_count_matches_array_default(entry: dict):
    """A compound (comma-separated) unit must have one segment per array element.

    ``test_compound_unit_only_on_array_type`` asserts that a comma-bearing unit
    only appears on an ``*_array`` type, and its docstring promises that "the
    comma count mirrors the element count" — but nothing actually enforces that
    correspondence. A compound unit encodes a *per-element* label (e.g.
    ``velocity_smoother.max_velocity`` is ``[vx, vy, vtheta]`` with unit
    ``"m/s, m/s, rad/s"``: three values, three units), so if the unit lists a
    different number of segments than the default vector has elements, one of the
    two is wrong — a dropped element, a stray comma, or a mismatched type/unit
    edit. This closes that gap: when the unit is compound *and* the default is a
    concrete list, the segment count (split on commas) must equal the default's
    length. Scalar-defaulted params (no concrete vector to measure against) are
    left to ``test_compound_unit_only_on_array_type``.
    """
    unit = entry.get("unit", "")
    default = entry.get("default")
    if not (isinstance(unit, str) and "," in unit and isinstance(default, list)):
        return
    segments = unit.split(",")
    assert len(segments) == len(default), (
        f"Param '{entry['param']}' has a compound unit {unit!r} with "
        f"{len(segments)} comma-separated segment(s) but its default vector "
        f"{default} has {len(default)} element(s); a per-element unit must carry "
        f"exactly one label per array element"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_tags_are_non_empty_strings(entry: dict):
    tags = entry.get("tags")
    assert isinstance(tags, list), f"Param '{entry['param']}' tags must be a list"
    for tag in tags:
        assert isinstance(tag, str) and tag.strip(), (
            f"Param '{entry['param']}' has an empty or non-string tag: {tag!r}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_tags_are_non_empty(entry: dict):
    """Every entry must carry at least one tag.

    ``param_row.matches_search`` adds ``any(q in tag.lower() for tag in
    defn.tags)`` to its match test (param_row.py) — tags are a curated,
    cross-cutting search vector (e.g. ``"safety"``, ``"performance"``) that the
    param name/description/category often do not contain. An entry that ships an
    empty ``tags`` list silently loses that recall path, so a user searching by a
    concept keyword would never surface it even though the param is conceptually a
    match. ``test_tags_are_non_empty_strings`` only validates the *elements* of the
    list (an empty list passes its element loop vacuously); this guards the list
    itself so every param stays tag-searchable, mirroring how
    ``test_impact_is_non_empty`` protects the schema's other core-value field.
    """
    tags = entry.get("tags")
    assert isinstance(tags, list) and tags, (
        f"Param '{entry['param']}' must have at least one tag "
        f"(tags feed param_row search); got {tags!r}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_tags_have_no_duplicates(entry: dict):
    """Tags on a single entry must be unique.

    Tags drive search/filtering in the GUI; a repeated tag adds no filtering
    value and reads as a copy-paste slip when authoring an entry. Comparing on
    the stripped, case-folded form also catches near-duplicates like
    ``"Safety"`` vs ``"safety"`` that would otherwise render as two chips.
    """
    tags = entry.get("tags") or []
    normalised = [t.strip().casefold() for t in tags if isinstance(t, str)]
    assert len(normalised) == len(set(normalised)), (
        f"Param '{entry['param']}' has duplicate tags: {tags}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_tags_have_no_surrounding_whitespace(entry: dict):
    """A tag must carry no leading/trailing (or whitespace-only) padding.

    ``test_tags_have_no_duplicates`` normalises every tag with
    ``.strip().casefold()`` before comparing, so the schema already treats
    ``"safety"`` and ``" safety "`` as the *same* tag — i.e. the intended stored
    form is the trimmed one, and a padded variant only escapes the duplicate
    guard when it happens to be the lone spelling of that concept. The element
    guard ``test_tags_are_non_empty_strings`` then lets it through, because
    ``" safety ".strip()`` is still truthy. This closes that gap for the single
    surviving case: require each tag to equal its stripped form so what the schema
    stores is exactly the canonical token the duplicate guard already assumes, and
    a whitespace-only tag (``"  "``) — truthy under ``.strip()``'s truthiness check
    but carrying no searchable text for ``param_row.matches_search``'s
    ``q in tag.lower()`` — is rejected rather than silently shipped. This is the
    tags mirror of ``test_unit_has_no_surrounding_whitespace``,
    ``test_prose_fields_have_no_surrounding_whitespace`` and
    ``test_enum_options_have_no_surrounding_whitespace``; store every tag trimmed.
    """
    tags = entry.get("tags") or []
    for tag in tags:
        if not isinstance(tag, str):
            continue  # element type is guarded by test_tags_are_non_empty_strings
        assert tag == tag.strip() and tag.strip(), (
            f"Param '{entry['param']}' has a tag {tag!r} with leading/trailing "
            f"whitespace (or whitespace-only); tags are normalised by strip() in "
            f"the duplicate guard and searched verbatim, so store the trimmed form"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_tags_are_lowercase(entry: dict):
    """A tag must be stored in its case-folded (lowercase) form.

    ``test_tags_have_no_duplicates`` compares tags on their ``.strip().casefold()``
    form, so the schema's canonical stored spelling of a tag is the case-folded
    one — yet that guard only *fires* when two spellings of the same concept
    coexist on one entry (e.g. ``"MPPI"`` alongside ``"mppi"``). A tag that ships
    as the lone, upper-/mixed-case spelling of its concept (``"MPPI"`` with no
    ``"mppi"`` present) passes the duplicate guard vacuously and the element guard
    ``test_tags_are_non_empty_strings`` (``"MPPI"`` is a truthy string), so it
    slips through. ``param_row.matches_search`` already lowercases every tag for
    matching (``q in tag.lower()``), so a stored capital buys nothing for search
    and only risks two entries tagging the same concept with different casing —
    one ``"MPPI"``, one ``"mppi"`` — which the casefolding duplicate guard would
    *not* flag across entries, fragmenting a would-be shared search vector. This
    requires each tag to already equal its case-folded form so what the schema
    stores is exactly the normalized token the duplicate guard assumes, mirroring
    ``test_category_is_canonical_format``'s lowercase rule for categories. All 296
    distinct tags in the schema already satisfy this.
    """
    tags = entry.get("tags") or []
    for tag in tags:
        if not isinstance(tag, str):
            continue  # element type is guarded by test_tags_are_non_empty_strings
        assert tag == tag.casefold(), (
            f"Param '{entry['param']}' has a tag {tag!r} that is not lowercase; "
            f"store the case-folded form {tag.casefold()!r} (tags are casefolded "
            f"by the duplicate guard and lowercased for search, so a stored "
            f"capital only risks a cross-entry case mismatch)"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_ros2_name_is_non_empty_string_when_present(entry: dict):
    """An explicit ``ros2_name`` must be a non-empty string.

    ``param_client.fetch_node_params`` intersects the schema against the names
    the running node actually reports using ``ros2_name`` — it builds
    ``ros2_names = [d.ros2_name for d in node_defs if d.ros2_name in existing_names]``
    and then looks up each live value by ``d.ros2_name`` (param_client.py). A
    JSON ``null`` slips through ``data.get("ros2_name", data["param"])`` as
    ``None`` (the default only applies when the key is absent), and a non-string
    (e.g. a number) is passed through verbatim; either one fails the
    ``in existing_names`` set membership silently, so the param would never bind
    to its live value and would always render as its schema default. ``from_dict``
    only falls back to ``param`` when the value is falsy (``__post_init__``), so a
    truthy non-string would survive — reject it here. Omit the key entirely to get
    the correct ``param`` fallback.
    """
    if "ros2_name" not in entry:
        return
    value = entry["ros2_name"]
    assert isinstance(value, str) and value.strip(), (
        f"Param '{entry['param']}' ros2_name must be a non-empty string when set, "
        f"got {value!r}; omit the key to fall back to the param name"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_ros2_name_leaf_matches_param(entry: dict):
    """An explicit ``ros2_name`` must be a namespace-prefixed form of ``param``.

    ``ros2_name`` only ever exists to add the qualifying prefix a running node
    reports for a parameter the GUI shows under the shorter ``param`` name — e.g.
    ``param`` ``projection_time`` binds to the live key ``controller.projection_time``
    (following_server), and ``param`` ``voxel_layer.scan.max_obstacle_height`` is
    reported verbatim (``ros2_name`` equal to ``param``). In every case the bound
    key must *end with* the ``param`` leaf: ``ros2_name == param`` or
    ``ros2_name.endswith("." + param)``.

    This matters because the two names are used for different things:
    ``fetch_node_params`` binds the live value by ``ros2_name`` while the GUI lists
    and groups the entry by ``param`` (param_client.py). If the leaf drifts from
    ``param`` (a typo like ``controller.projection_timeout`` against
    ``projection_time``), the lookup misses ``existing_names`` silently, exactly as
    ``test_ros2_name_is_non_empty_string_when_present`` describes, and the param
    renders as its schema default forever while appearing correctly labelled.
    """
    value = entry.get("ros2_name")
    if not (isinstance(value, str) and value.strip()):
        return
    param = entry["param"]
    assert value == param or value.endswith("." + param), (
        f"Param '{entry['param']}' ros2_name {value!r} must end with the param "
        f"leaf '{param}' (ros2_name is only a namespace-prefixed form of param); "
        f"a drifting leaf binds the wrong live key and the param silently renders "
        f"as its schema default"
    )


# The closed set of follow-up actions understood by the app. Keep in sync with
# the ``post_set_action`` docstring in nav2_config/types/params.py and the
# dispatch in node.py. A typo here (e.g. "restart_stak") would silently be
# treated as "no action", so the value must come from this vocabulary.
VALID_POST_SET_ACTIONS = {
    None,
    "clear_costmaps",
    "load_map",
    "nomotion_update",
    "restart_stack",
    "restart_node",
    "restart_controller",
}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_post_set_action_is_valid(entry: dict):
    """post_set_action must be null or one of the known follow-up actions.

    The value is dispatched by string comparison in node.py; an unrecognised
    string is silently ignored, so the change would appear to take effect while
    its required service call / restart notification never fires.
    """
    action = entry.get("post_set_action")
    assert action in VALID_POST_SET_ACTIONS, (
        f"Param '{entry['param']}' has unknown post_set_action {action!r}; "
        f"expected null or one of {sorted(a for a in VALID_POST_SET_ACTIONS if a)}"
    )


# A post_set_action that only takes effect after a restart is logically
# incompatible with a live hot-reload: the value cannot both apply immediately
# and require the owning node/stack/controller to be restarted first.
RESTART_POST_SET_ACTIONS = {"restart_stack", "restart_node", "restart_controller"}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_hot_reload_not_contradicted_by_restart_action(entry: dict):
    """A ``hot_reload: true`` param must not carry a restart ``post_set_action``.

    ``post_set_action`` values ``restart_stack``/``restart_node``/
    ``restart_controller`` all document (types/params.py) that the new value does
    *not* take effect until the owning stack/node/controller is restarted —
    ``restart_stack`` even suppresses the auto-apply and only emits
    ``restart_suggested`` (node.py). ``hot_reload`` asserts the opposite: the
    change applies live. A param claiming both would tell the GUI it reloaded hot
    while the value silently sits inert until a restart, so the two must not
    coexist.
    """
    if entry.get("post_set_action") in RESTART_POST_SET_ACTIONS:
        assert entry.get("hot_reload") is not True, (
            f"Param '{entry['param']}' has post_set_action "
            f"'{entry.get('post_set_action')}' (needs a restart to apply) but is "
            f"marked hot_reload: true; a restart-gated value cannot reload live"
        )


# Node-scoped follow-up actions: ``node._run_post_set_action`` dispatches each of
# these against the *running node's own* service (node.py: ``clear_costmaps(node_name)``,
# ``load_map(map_url, node_name)``, ``nomotion_update(node_name)``), and
# ``restart_controller`` is only meaningful for the controller plugin host. So each
# may only sit on a node that actually exposes the corresponding service:
#   - clear_costmaps  -> the costmap nodes that expose clear_entirely_* services
#   - load_map        -> nav2_map_server instances that expose a load_map service
#     (map_server proper plus the two filter-mask servers, which are MapServer nodes)
#   - nomotion_update -> AMCL's /request_nomotion_update service only
#   - restart_controller -> the controller_server, which hosts the controller plugin
# ``restart_stack``/``restart_node`` are deliberately omitted: they are generic
# (any node/stack can be restarted) and carry no per-node service dependency.
ACTION_ALLOWED_NODES = {
    "clear_costmaps": {"local_costmap", "global_costmap"},
    "load_map": {"map_server", "keepout_filter_mask_server", "speed_filter_mask_server"},
    "nomotion_update": {"amcl"},
    "restart_controller": {"controller_server"},
}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_node_scoped_post_set_action_matches_node(entry: dict):
    """A node-scoped ``post_set_action`` must sit on a node that exposes its service.

    ``node._run_post_set_action`` dispatches the follow-up against the *running
    node's own* service, passing the live ``node_name`` straight through:
    ``clear_costmaps(node_name)``, ``load_map(map_url, node_name)`` and
    ``nomotion_update(node_name)`` (node.py). Those services only exist on the
    nodes that host them — the ``clear_entirely_*`` services live on the costmap
    nodes, ``load_map`` on ``nav2_map_server`` instances (``map_server`` and the two
    filter-mask servers, which are MapServer nodes), and ``/request_nomotion_update``
    on AMCL. ``restart_controller`` likewise only makes sense on ``controller_server``,
    the node that reads the controller plugin at configure time. If one of these
    actions were attached to a param on the wrong node, the set would appear to
    succeed while the follow-up fired a service the node cannot answer — a silent
    no-op that ``test_post_set_action_is_valid`` (which only checks the action is a
    known string) cannot catch. This guards the action→node binding so each stays on
    a node that can actually honour it. ``restart_stack``/``restart_node`` are generic
    (no per-node service dependency) and are intentionally not constrained here.
    """
    action = entry.get("post_set_action")
    allowed = ACTION_ALLOWED_NODES.get(action)
    if allowed is None:
        return  # action is None, generic, or validated by test_post_set_action_is_valid
    assert entry["node"] in allowed, (
        f"Param '{entry['param']}' on node '{entry['node']}' has post_set_action "
        f"'{action}', but that action is dispatched against the node's own service "
        f"and is only valid on {sorted(allowed)}; on '{entry['node']}' it would fire "
        f"a service the node does not expose (a silent no-op)"
    )


# ---------------------------------------------------------------------------
# Default value type matching
# ---------------------------------------------------------------------------


TYPE_PYTHON_MAP = {
    "double": float,
    "int": int,
    "bool": bool,
    "string": str,
    "string_array": list,
    "double_array": list,
    "int_array": list,
}

# Expected Python element type for each array param type. bool is deliberately
# excluded from the numeric arrays even though it subclasses int.
ARRAY_ELEMENT_TYPE = {
    "string_array": (str,),
    "double_array": (int, float),
    "int_array": (int,),
}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_default_type_matches_declared_type(entry: dict):
    declared = entry["type"]
    default = entry["default"]
    expected_py_type = TYPE_PYTHON_MAP.get(declared)

    if expected_py_type is None:
        return  # Unknown type tested elsewhere

    # JSON numbers: "double" may have an int default (e.g., 20 for 20.0) — accept both
    if declared == "double":
        assert isinstance(default, (int, float)), (
            f"Param '{entry['param']}' declared double but default is {type(default)}"
        )
    else:
        assert isinstance(default, expected_py_type), (
            f"Param '{entry['param']}' declared {declared} but default is {type(default).__name__}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_numeric_scalar_default_is_not_bool(entry: dict):
    """A scalar ``int``/``double`` default must not be a JSON boolean.

    ``test_default_type_matches_declared_type`` checks ``isinstance(default, int)``
    for numeric scalars, but ``bool`` subclasses ``int`` so a stray ``true``/``false``
    default slips through — the same trap the array test explicitly guards against
    (see ``test_array_default_elements_match_type``). A bool where a number is
    expected would flow into the slider/numeric set-path as ``0``/``1`` and mis-render
    the param, so reject it here to keep the scalar and array checks symmetric.
    """
    if entry["type"] not in ("int", "double"):
        return
    assert not isinstance(entry["default"], bool), (
        f"Param '{entry['param']}' declared {entry['type']} but default is a bool "
        f"({entry['default']!r}); use a numeric literal"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_array_default_elements_match_type(entry: dict):
    """Array-typed params must default to a list whose elements match the scalar type.

    ``bool`` is rejected for the numeric arrays even though it subclasses ``int``,
    so a stray ``true`` in a ``double_array``/``int_array`` default is caught.
    """
    declared = entry["type"]
    elem_types = ARRAY_ELEMENT_TYPE.get(declared)
    if elem_types is None:
        return
    default = entry["default"]
    assert isinstance(default, list), (
        f"Param '{entry['param']}' declared {declared} but default is "
        f"{type(default).__name__}, not a list"
    )
    numeric = declared in ("double_array", "int_array")
    for i, value in enumerate(default):
        if numeric and isinstance(value, bool):
            raise AssertionError(
                f"Param '{entry['param']}' {declared} default has a bool at index {i}"
            )
        assert isinstance(value, elem_types), (
            f"Param '{entry['param']}' {declared} default has "
            f"{type(value).__name__} at index {i}, expected "
            f"{'/'.join(t.__name__ for t in elem_types)}"
        )


# ---------------------------------------------------------------------------
# Range consistency
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_range_is_object_when_present(entry: dict):
    """A ``range``, when present, must be a JSON object (dict), never a list/scalar.

    ``Nav2ParamDef.from_dict`` builds ``ParamRange`` from ``range.get("min")`` /
    ``range.get("max")`` / ``range.get("options")`` (nav2_config/types/params.py) —
    the ``.get`` calls presuppose a mapping. Nearly every range guard in this suite
    reaches for ``range.get(...)`` too: ``test_range_min_less_than_max`` and
    ``test_numeric_default_within_range`` call it unconditionally, so a ``range``
    that was authored as a JSON array (e.g. ``[0.0, 1.0]`` instead of
    ``{"min": 0.0, "max": 1.0}``) or a bare scalar would raise an opaque
    ``AttributeError: 'list' object has no attribute 'get'`` mid-test rather than a
    clear schema-shape failure — while the guards that *do* defend with
    ``isinstance(raw_range, dict)`` (``test_range_has_only_known_keys``) would
    silently skip it. This asserts the container shape up front so a malformed
    ``range`` surfaces as a legible error pointing at the offending param. A missing
    or null ``range`` is valid (the param simply has no bounds/options) and is left
    to the dedicated guards.
    """
    raw_range = entry.get("range")
    if raw_range is None:
        return  # absence of a range is valid; nothing to constrain
    assert isinstance(raw_range, dict), (
        f"Param '{entry['param']}' range must be a JSON object with min/max/options "
        f"keys, got {type(raw_range).__name__} ({raw_range!r}); the ParamRange "
        f"parser and every range guard call range.get(...), which only works on a "
        f"mapping"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_range_min_less_than_max(entry: dict):
    raw_range = entry.get("range")
    if not raw_range:
        return
    mn = raw_range.get("min")
    mx = raw_range.get("max")
    if mn is not None and mx is not None:
        assert mn < mx, (
            f"Param '{entry['param']}' has range min ({mn}) >= max ({mx})"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_numeric_default_within_range(entry: dict):
    """Default values for numeric params should be within their declared range."""
    raw_range = entry.get("range")
    if not raw_range:
        return
    if entry["type"] not in ("double", "int"):
        return
    mn = raw_range.get("min")
    mx = raw_range.get("max")
    default = entry["default"]
    if mn is not None:
        assert default >= mn, (
            f"Param '{entry['param']}' default {default} < range min {mn}"
        )
    if mx is not None:
        assert default <= mx, (
            f"Param '{entry['param']}' default {default} > range max {mx}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_numeric_range_bounds_are_numeric(entry: dict):
    """A numeric range's min/max bounds must themselves be numbers.

    ``ParamRange`` feeds these into the slider widget and into the
    ``min < max`` / default-within-range comparisons above. A stray string
    bound (e.g. ``"0.0"``) would raise a ``TypeError`` at comparison time or
    silently mis-clamp the slider, so bounds must be real numbers. ``bool`` is
    rejected even though it subclasses ``int``.
    """
    raw_range = entry.get("range")
    if not raw_range:
        return
    for key in ("min", "max"):
        value = raw_range.get(key)
        if value is None:
            continue
        assert not isinstance(value, bool) and isinstance(value, (int, float)), (
            f"Param '{entry['param']}' range {key} must be a number, "
            f"got {type(value).__name__} ({value!r})"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_int_range_bounds_are_integers(entry: dict):
    """An ``int``-typed param's ``range.min``/``range.max`` must be whole numbers.

    ``ParamSlider`` builds its integer path from these bounds (param_slider.py):
    with ``is_int=True`` the QSpinBox uses ``setMinimum(int(self._min))`` /
    ``setMaximum(int(self._max))`` — so a fractional bound like ``0.5`` is
    silently truncated to ``0`` and the declared limit is lost. Worse,
    ``_pos_to_value`` returns ``self._min + pos``: a fractional ``min`` makes the
    slider emit non-integer values (``0.5``, ``1.5`` …) for a param the schema
    declares as ``int``, which the integer set-path cannot faithfully represent.
    ``test_numeric_range_bounds_are_numeric`` only checks the bounds are numbers;
    this narrows that for int params so a stray float bound surfaces at test time.
    ``bool`` is rejected even though it subclasses ``int``.
    """
    if entry["type"] != "int":
        return
    raw_range = entry.get("range")
    if not isinstance(raw_range, dict):
        return
    for key in ("min", "max"):
        value = raw_range.get(key)
        if value is None:
            continue
        assert not isinstance(value, bool) and isinstance(value, int), (
            f"Param '{entry['param']}' is type int but range {key} is "
            f"{type(value).__name__} ({value!r}); use a whole-number bound "
            f"(fractional bounds are truncated by the int ParamSlider)"
        )


# The only keys ``ParamRange.from_dict`` reads out of a ``range`` object
# (nav2_config/types/params.py). Any other key in the JSON is silently dropped
# during parsing.
VALID_RANGE_KEYS = {"min", "max", "options"}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_range_has_only_known_keys(entry: dict):
    """A ``range`` object may only contain the keys ParamRange understands.

    ``Nav2ParamDef.from_dict`` builds ``ParamRange`` from exactly
    ``range.get("min")``, ``range.get("max")`` and ``range.get("options")``
    (nav2_config/types/params.py); any other key is silently ignored. So a
    typo'd bound (e.g. ``"maximum"``, ``"mn"``) or an unsupported concept (e.g.
    ``"step"``) would parse without error while the intended constraint never
    reaches the slider/dropdown — the param would render as if that bound were
    absent. Reject stray keys here so the mistake surfaces at test time.
    """
    raw_range = entry.get("range")
    if not isinstance(raw_range, dict):
        return
    extra = set(raw_range) - VALID_RANGE_KEYS
    assert not extra, (
        f"Param '{entry['param']}' range has unrecognised key(s) {sorted(extra)}; "
        f"only {sorted(VALID_RANGE_KEYS)} are read by ParamRange (others are "
        f"silently dropped during parsing)"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_range_declares_at_least_one_constraint(entry: dict):
    """A ``range`` object, when present, must declare at least one of min/max/options.

    ``Nav2ParamDef.from_dict`` only builds a ``ParamRange`` when ``raw_range`` is
    truthy (nav2_config/types/params.py: ``if raw_range:``), then reads exactly
    ``min``/``max``/``options`` out of it. A range that carries none of those three
    meaningful keys — either an empty object ``{}`` or one where all three are
    explicitly ``null`` — is pure noise: the empty-object form is falsy and parses
    to ``range=None`` (so the author's intent to bound the param is silently lost),
    while the all-null form constructs a ``ParamRange`` whose every field is ``None``
    and which therefore constrains nothing in the slider/dropdown yet still reads as
    a "has a range" entry. ``test_range_is_object_when_present`` and
    ``test_range_has_only_known_keys`` both accept these shapes, so neither catches
    the mistake. Require a present range to actually say something so a stripped or
    typo'd range (e.g. the bounds were meant to be ``min``/``max`` but got dropped)
    surfaces at test time instead of rendering as an unbounded free-form input.
    """
    raw_range = entry.get("range")
    if raw_range is None:
        return  # absence of a range is valid; nothing to constrain
    if not isinstance(raw_range, dict):
        return  # shape is enforced by test_range_is_object_when_present
    has_constraint = any(
        raw_range.get(key) is not None for key in ("min", "max", "options")
    )
    assert has_constraint, (
        f"Param '{entry['param']}' declares a range object with no meaningful "
        f"min/max/options ({raw_range!r}); either give it a real bound/options list "
        f"or drop the range entirely (an empty or all-null range constrains nothing "
        f"and is silently discarded or ignored by ParamRange)"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_numeric_range_bounds_only_on_scalar_numeric_type(entry: dict):
    """A numeric ``range.min``/``range.max`` may only appear on scalar ``double``/``int`` params.

    ``param_row._make_input_widget`` only builds a ``ParamSlider`` when
    ``defn.type in ('double', 'int')`` *and* both ``range.min`` and ``range.max``
    are set (param_row.py). For any other type — ``bool``, ``string``, or the
    array types (which have no slider path) — the min/max bounds are silently
    ignored and the param falls through to a free-form ``ParamInput`` text box,
    so the declared range never constrains the value the user can enter. This is
    the numeric mirror of ``test_enum_options_only_on_string_type``: keep bounds
    on the types that can actually honour them.
    """
    raw_range = entry.get("range") or {}
    if raw_range.get("min") is None and raw_range.get("max") is None:
        return
    assert entry["type"] in ("double", "int"), (
        f"Param '{entry['param']}' is type '{entry['type']}' but defines a numeric "
        f"range.min/range.max; slider bounds are only honoured on scalar double/int "
        f"params (other types render as a free-form ParamInput that ignores the range)"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_enum_options_valid_and_contain_default(entry: dict):
    """Discrete ``range.options`` must be a non-empty list of non-empty strings,
    and a string default must be one of those options.

    ``param_select.ParamSelect`` populates a QComboBox from ``range.options``;
    if the schema default is absent from that list the widget opens on a value
    the dropdown cannot represent, so the two must stay in sync.
    """
    raw_range = entry.get("range")
    if not raw_range or "options" not in raw_range:
        return
    options = raw_range["options"]
    assert isinstance(options, list) and options, (
        f"Param '{entry['param']}' range.options must be a non-empty list"
    )
    for opt in options:
        assert isinstance(opt, str) and opt.strip(), (
            f"Param '{entry['param']}' has an empty or non-string option: {opt!r}"
        )
    default = entry.get("default")
    if isinstance(default, str):
        assert default in options, (
            f"Param '{entry['param']}' default {default!r} is not among its "
            f"range.options {options}"
        )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_enum_options_have_no_duplicates(entry: dict):
    """``range.options`` must not repeat a value.

    ``param_select.ParamSelect`` adds every option to its QComboBox verbatim, so
    a duplicated entry produces two identical rows in the dropdown. Beyond the
    cosmetic clutter, selecting "the" value becomes ambiguous and index-based
    logic can land on the wrong row, so the discrete choices must be distinct.
    This is the enum mirror of ``test_tags_have_no_duplicates``.
    """
    raw_range = entry.get("range")
    if not raw_range or not isinstance(raw_range.get("options"), list):
        return
    options = raw_range["options"]
    duplicates = sorted({opt for opt in options if options.count(opt) > 1})
    assert not duplicates, (
        f"Param '{entry['param']}' range.options contains duplicate value(s) "
        f"{duplicates}; each discrete choice must appear once"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_enum_options_only_on_string_type(entry: dict):
    """``range.options`` may only appear on ``string``-typed params.

    ``param_row._make_input_widget`` dispatches on options *before* the numeric
    slider branch: any param carrying ``range.options`` becomes a ``ParamSelect``
    dropdown (param_row.py), and ``ParamSelect`` emits/returns the raw option
    *string* (its ``value_changed`` signal is typed ``str`` and ``get_value``
    returns ``currentText()``). If a ``double``/``int``/``bool`` param were given
    options it would silently render as a string dropdown whose selections the
    numeric/bool set-path cannot faithfully convert, so options must stay on
    string params only.
    """
    raw_range = entry.get("range")
    if not raw_range or raw_range.get("options") is None:
        return
    assert entry["type"] == "string", (
        f"Param '{entry['param']}' is type '{entry['type']}' but defines "
        f"range.options; discrete options are only supported on string params "
        f"(they render as a string ParamSelect dropdown)"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_range_options_and_bounds_are_mutually_exclusive(entry: dict):
    """A ``range`` must not carry both ``options`` and a numeric ``min``/``max``.

    ``param_row._make_input_widget`` tests ``defn.range.options`` *before* the
    numeric slider branch (param_row.py): the first ``if`` builds a ``ParamSelect``
    dropdown and returns, so the ``min``/``max`` slider branch below it is never
    reached. An entry that declares both would therefore render as a dropdown and
    silently discard its declared bounds — the two are alternative widget
    representations, never combined. Reject the overlap here so the intent (enum
    *or* slider) is unambiguous at authoring time. This is the range-object mirror
    of the type-guard tests ``test_enum_options_only_on_string_type`` and
    ``test_numeric_range_bounds_only_on_scalar_numeric_type``.
    """
    raw_range = entry.get("range")
    if not isinstance(raw_range, dict):
        return
    if raw_range.get("options") is None:
        return
    has_bound = raw_range.get("min") is not None or raw_range.get("max") is not None
    assert not has_bound, (
        f"Param '{entry['param']}' range defines both options and min/max; a param "
        f"is rendered as either a ParamSelect dropdown (options) or a ParamSlider "
        f"(min/max), never both — the options branch wins and the bounds are dropped"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_enum_options_have_no_surrounding_whitespace(entry: dict):
    """A ``range.options`` value must carry no leading/trailing whitespace.

    ``param_select.ParamSelect`` adds each option verbatim to its QComboBox
    (``addItems(options)``) and ``get_value`` returns ``currentText()`` unchanged,
    so a padded option like ``" GridBased"`` would both render misaligned in the
    dropdown and be written back to the live param with its padding intact. It is
    also matched by equality against the schema ``default`` in
    ``test_enum_options_valid_and_contain_default``: a default stored trimmed but
    an option stored padded (or vice versa) would silently fail the
    default-in-options contract. ``test_enum_options_valid_and_contain_default``
    only checks each option is non-empty (``opt.strip()`` is truthy for ``" x "``),
    so padding slips through it. This is the enum-option mirror of
    ``test_unit_has_no_surrounding_whitespace`` and
    ``test_prose_fields_have_no_surrounding_whitespace``; store every option in its
    trimmed form.
    """
    raw_range = entry.get("range")
    if not isinstance(raw_range, dict) or not isinstance(raw_range.get("options"), list):
        return
    for opt in raw_range["options"]:
        if not isinstance(opt, str):
            continue  # type is guarded by test_enum_options_valid_and_contain_default
        assert opt == opt.strip(), (
            f"Param '{entry['param']}' range option {opt!r} has leading/trailing "
            f"whitespace; options render verbatim in the ParamSelect dropdown and "
            f"are matched by equality to the default, so store the trimmed form"
        )


# ---------------------------------------------------------------------------
# Parsed dataclass tests
# ---------------------------------------------------------------------------


def test_load_schema_returns_list(parsed_params):
    assert isinstance(parsed_params, list)
    assert len(parsed_params) > 0


def test_load_schema_returns_nav2paramdef(parsed_params):
    for p in parsed_params:
        assert isinstance(p, Nav2ParamDef), f"Expected Nav2ParamDef, got {type(p)}"


def test_parsed_param_range_type(parsed_params):
    for p in parsed_params:
        if p.range is not None:
            assert isinstance(p.range, ParamRange), (
                f"Param '{p.param}' range should be ParamRange, got {type(p.range)}"
            )


def test_parsed_param_tags_are_list(parsed_params):
    for p in parsed_params:
        assert isinstance(p.tags, list), f"Param '{p.param}' tags must be a list"


def test_all_nodes_covered(parsed_params):
    """Every node in ``KNOWN_NODES`` must have at least one parameter.

    ``KNOWN_NODES`` is the closed set of Nav2 lifecycle nodes the schema claims
    to cover (``test_node_is_known`` also rejects any entry whose ``node`` is not
    in it). This guards the other direction: that none of those nodes is left
    with *zero* parameters — a node that silently dropped out of the schema would
    render as an empty section in the GUI. The expected count is ``len(KNOWN_NODES)``
    rather than a hardcoded number so adding a node to the set cannot leave this
    docstring stale.
    """
    covered = {p.node for p in parsed_params}
    missing = KNOWN_NODES - covered
    assert not missing, f"These Nav2 nodes have no parameters in the schema: {missing}"


def test_node_param_uniqueness(parsed_params):
    """Each (node, param) pair must be unique."""
    seen: set[tuple[str, str]] = set()
    for p in parsed_params:
        key = (p.node, p.param)
        assert key not in seen, f"Duplicate (node, param): {key}"
        seen.add(key)


def test_effective_ros2_name_unique_per_node(parsed_params):
    """Each node's effective ``ros2_name`` (explicit ``ros2_name`` or the ``param``
    fallback) must be unique.

    ``param_client.fetch_node_params`` binds schema entries to live values by
    ``ros2_name``: it builds ``ros2_names = [d.ros2_name for d in node_defs if
    d.ros2_name in existing_names]`` and then keys the fetched values by that same
    ``ros2_name`` (param_client.py). If two entries under one node resolve to the
    same ``ros2_name`` — e.g. one param sets an explicit ``ros2_name`` that equals
    another param's bare name — both rows would read back the *same* live value and
    a set/undo on one would silently target the other. ``test_node_param_uniqueness``
    only guards the display-side ``(node, param)`` key, so the ROS-facing name needs
    its own check. ``Nav2ParamDef.__post_init__`` already falls back to ``param``
    when ``ros2_name`` is falsy, so ``p.ros2_name`` here is the effective name.
    """
    seen: dict[tuple[str, str], str] = {}
    for p in parsed_params:
        key = (p.node, p.ros2_name)
        assert key not in seen, (
            f"Node '{p.node}' has two params resolving to the same live "
            f"ros2_name '{p.ros2_name}': '{seen[key]}' and '{p.param}'; "
            f"they would bind to the same value on the running node"
        )
        seen[key] = p.param


# Parameter keys that appear in Nav2's *sample* nav2_params.yaml but do not
# match the name the owning node actually declares in source — so a schema entry
# under the mislabeled key would never bind on a running node (it fails the
# ``ros2_name in existing_names`` set membership in
# ``param_client.fetch_node_params``) and would always render as its schema
# default while silently masking the correctly-named entry. Each maps
# (node, wrong_key) -> the real declared param, with the source that proves it.
# Extend this as new sample-YAML mislabels are found.
#
#   docking_server.simulation_step: the bundled nav2_params.yaml lists
#   ``controller: { ... simulation_step: 0.1 ... }``, but the docking controller
#   declares ``controller.simulation_time_step`` (default 0.1) in
#   nav2_docking/opennav_docking/src/controller.cpp. The schema carries the
#   correct ``controller.simulation_time_step`` entry (the full dotted name the
#   node reports, which is what binds — a bare ``simulation_time_step`` would not
#   match ``existing_names`` either); this guard stops a future maintainer (e.g.
#   following the auto-generated param-gap backlog, which reads the sample YAML)
#   from adding the dead ``simulation_step`` key.
KNOWN_SAMPLE_YAML_MISLABELS = {
    ("docking_server", "simulation_step"): "controller.simulation_time_step",
}


@pytest.mark.parametrize(
    "wrong_key,correct_param",
    [
        pytest.param((node, wrong), correct, id=f"{node}.{wrong}")
        for (node, wrong), correct in KNOWN_SAMPLE_YAML_MISLABELS.items()
    ],
)
def test_no_known_sample_yaml_mislabels(parsed_params, wrong_key, correct_param):
    """The schema must not adopt a parameter key that Nav2's sample YAML mislabels.

    A few keys in the bundled ``nav2_params.yaml`` do not match the name the
    owning node actually declares in source. The auto-generated param-gap backlog
    is derived from that sample YAML, so it keeps surfacing such a key as a
    "missing" parameter — but adding it would be a silent defect: the wrong name
    fails the ``ros2_name in existing_names`` set membership in
    ``param_client.fetch_node_params``, so the entry would never bind to a running
    node and would always render as its schema default, masking the correctly
    named entry. This asserts, for each known mislabel, that the dead key is
    absent *and* its correctly-declared counterpart is present under the same
    node. See ``KNOWN_SAMPLE_YAML_MISLABELS`` for the per-case source citation.
    """
    node, wrong = wrong_key
    names = {(p.node, p.param) for p in parsed_params}
    assert (node, wrong) not in names, (
        f"Schema contains the sample-YAML-mislabeled key '{node}.{wrong}', which "
        f"does not match the name the node declares in source; it would never "
        f"bind on a running node. Use '{node}.{correct_param}' instead."
    )
    assert (node, correct_param) in names, (
        f"Schema is missing the correctly-declared '{node}.{correct_param}' "
        f"(the real name for the mislabeled '{wrong}')."
    )


# Per-instance plugin parameters whose *leaf* name collides with a node-level
# parameter of the same name under the same node, so they cannot be represented
# as a bare-leaf plugin entry in this schema. Each maps
# (node, leaf) -> (source_file, declared_default) with the source that proves the
# leaf is really declared.
#
# The collision_monitor hosts its Polygon and Source objects as sub-parameters
# namespaced by the instance name the user picks (e.g. ``PolygonStop.enabled``,
# ``scan.source_timeout``). The Polygon and Source *base classes* each declare a
# ``.enabled`` leaf, and Source additionally declares a ``.source_timeout`` leaf:
#   - nav2_collision_monitor/src/polygon.cpp:   ``<name>.enabled`` (default true)
#   - nav2_collision_monitor/src/source.cpp:    ``<name>.enabled`` (default true)
#   - nav2_collision_monitor/src/source.cpp:    ``<name>.source_timeout``
#     (default = the node-level ``source_timeout``, 2.0)
# These are genuine, user-settable parameters, but the collision_monitor plugin
# entries in this schema are stored under their *bare* leaf name (``min_points``,
# ``topic``, ``visualize`` …) because the instance name is chosen at runtime and
# is not known to the schema. The node itself ALSO declares top-level ``enabled``
# and ``source_timeout`` params. Adding a plugin entry whose ``param``/``ros2_name``
# is the bare ``enabled`` or ``source_timeout`` would therefore duplicate the
# node-level entry on both the display key ``(node, param)`` and the effective
# ``ros2_name`` — breaking ``test_node_param_uniqueness`` and
# ``test_effective_ros2_name_unique_per_node`` — which is exactly what happens if
# one follows a source scan and tries to "close the gap". This guard records that
# these leaves are known and deliberately represented only by the node-level
# params, so a future maintainer does not re-attempt the broken addition.
# Representing them per-instance would need the schema/GUI to support an
# instance-prefixed plugin-param key (e.g. ``<PolygonName>.enabled``), which the
# current bare-leaf plugin model does not express.
KNOWN_PLUGIN_LEAF_COLLISIONS = {
    ("collision_monitor", "enabled"): ("polygon.cpp / source.cpp", True),
    ("collision_monitor", "source_timeout"): ("source.cpp", 2.0),
}


@pytest.mark.parametrize(
    "node,leaf",
    [
        pytest.param(node, leaf, id=f"{node}.{leaf}")
        for (node, leaf) in KNOWN_PLUGIN_LEAF_COLLISIONS
    ],
)
def test_known_plugin_leaf_collisions_have_single_node_entry(parsed_params, node, leaf):
    """A plugin leaf that collides with a node-level param must not be duplicated.

    For each documented collision (see ``KNOWN_PLUGIN_LEAF_COLLISIONS``), the leaf
    name is declared both by a collision_monitor plugin base class (per instance,
    e.g. ``PolygonStop.enabled``) and as a top-level node parameter. Because this
    schema stores collision_monitor plugin params under their bare leaf name, the
    plugin form cannot be added without duplicating the node-level entry. This
    asserts exactly one entry carries that ``(node, leaf)`` key and that it is the
    node-level (non-plugin) one — pinning the deliberate single-entry
    representation so a source-driven "gap close" cannot silently reintroduce the
    duplicate the uniqueness tests would reject.
    """
    matches = [p for p in parsed_params if p.node == node and p.param == leaf]
    assert len(matches) == 1, (
        f"'{node}.{leaf}' should have exactly one schema entry (the node-level "
        f"param); found {len(matches)}. The per-instance plugin form of this leaf "
        f"cannot be added under its bare name without colliding — see "
        f"KNOWN_PLUGIN_LEAF_COLLISIONS."
    )
    assert matches[0].plugin is None, (
        f"'{node}.{leaf}' must be the node-level (plugin=None) param, not a "
        f"plugin-specific entry; got plugin={matches[0].plugin!r}."
    )


# The full set of parameters the SimpleChargingDock plugin declares in source,
# mapped to the exact default each ``declare_or_get_parameter`` call uses, from
# nav2_docking/opennav_docking/src/simple_charging_dock.cpp (ROS 2 Jazzy). The
# schema's core promise is accurate defaults, yet nothing pins a specific real
# value — the generic tests only check structural consistency (a default that
# matches its own declared ``type``), so a silent edit from 0.5 to 5.0 would
# pass. This table locks the dock plugin's defaults to source truth and, via
# ``test_simple_charging_dock_param_set_matches_source``, also forbids a
# hallucinated or dropped plugin param. Update it only alongside a verified
# upstream change, citing the source line.
SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS = {
    "use_battery_status": True,
    "detector_service_name": "",
    "detector_service_timeout": 5.0,
    "subscribe_toggle": False,
    "use_external_detection_pose": False,
    "external_detection_timeout": 1.0,
    "external_detection_translation_x": -0.20,
    "external_detection_translation_y": 0.0,
    "external_detection_rotation_yaw": 0.0,
    "external_detection_rotation_pitch": 1.57,
    "external_detection_rotation_roll": -1.57,
    "filter_coef": 0.1,
    "charging_threshold": 0.5,
    "use_stall_detection": False,
    "stall_joint_names": [],
    "stall_velocity_threshold": 1.0,
    "stall_effort_threshold": 1.0,
    "docking_threshold": 0.05,
    "staging_x_offset": -0.7,
    "staging_yaw_offset": 0.0,
    "dock_direction": "forward",
    "rotate_to_dock": False,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS.items()],
)
def test_simple_charging_dock_default_matches_source(parsed_params, param, expected_default):
    """Each SimpleChargingDock plugin param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from ``simple_charging_dock.cpp``; see
    ``SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.plugin == "SimpleChargingDock" and p.param == param
    ]
    assert matches, f"SimpleChargingDock param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_simple_charging_dock_param_set_matches_source(parsed_params):
    """The schema's SimpleChargingDock plugin params must be exactly the source set.

    A missing entry means lost coverage; an extra entry means a hallucinated
    parameter that would never bind on a running node. Both are regressions this
    pins against ``SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS`` (from
    simple_charging_dock.cpp).
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "docking_server" and p.plugin == "SimpleChargingDock"
    }
    expected = set(SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"SimpleChargingDock schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The full set of parameters the SimpleNonChargingDock plugin declares in source,
# mapped to the exact default each ``declare_or_get_parameter`` call uses, from
# nav2_docking/opennav_docking/src/simple_non_charging_dock.cpp (ROS 2 Jazzy).
# SimpleNonChargingDock is the docking_server's *second* bundled dock plugin
# (registered in opennav_docking/plugins.xml alongside SimpleChargingDock); it is
# a strict subset of the charging dock, declaring every charging-dock parameter
# except the two battery-specific ones (``use_battery_status`` and
# ``charging_threshold``), with identical defaults. The bundled sample
# nav2_params.yaml only configures one dock plugin, so the auto-generated
# param-gap backlog never surfaces this plugin — yet real users select it for
# non-charging docks. Because the schema keys a parameter by its bare
# ``(node, param)`` name (shared across both dock plugins), these entries already
# exist under docking_server; this table pins that the non-charging plugin's full
# declared set is covered with source-correct defaults, and
# ``test_simple_non_charging_dock_is_charging_dock_subset`` locks the subset
# relationship so neither list can silently drift. Update it only alongside a
# verified upstream change, citing the source line.
SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS = {
    "use_external_detection_pose": False,
    "external_detection_timeout": 1.0,
    "external_detection_translation_x": -0.20,
    "external_detection_translation_y": 0.0,
    "external_detection_rotation_yaw": 0.0,
    "external_detection_rotation_pitch": 1.57,
    "external_detection_rotation_roll": -1.57,
    "filter_coef": 0.1,
    "detector_service_name": "",
    "detector_service_timeout": 5.0,
    "subscribe_toggle": False,
    "use_stall_detection": False,
    "stall_joint_names": [],
    "stall_velocity_threshold": 1.0,
    "stall_effort_threshold": 1.0,
    "docking_threshold": 0.05,
    "staging_x_offset": -0.7,
    "staging_yaw_offset": 0.0,
    "dock_direction": "forward",
    "rotate_to_dock": False,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS.items()],
)
def test_simple_non_charging_dock_default_matches_source(parsed_params, param, expected_default):
    """Each SimpleNonChargingDock param must be covered with its source default.

    SimpleNonChargingDock shares its parameter names (and defaults) with
    SimpleChargingDock, so the schema's existing ``docking_server`` entries carry
    these values; this guards that every parameter the non-charging plugin
    declares in ``simple_non_charging_dock.cpp`` is present and source-accurate,
    independent of which dock plugin the entry is attributed to. See
    ``SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.param == param
    ]
    assert matches, (
        f"SimpleNonChargingDock param '{param}' is missing from the schema"
    )
    actual = matches[0].default
    if isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_simple_non_charging_dock_is_charging_dock_subset():
    """SimpleNonChargingDock's param set must be the charging dock minus battery keys.

    Both plugins are declared in the same source tree and share the same bare
    parameter names; the non-charging dock declares every charging-dock parameter
    except the two battery-specific ones. Pinning this relationship means a future
    edit to either source table (``SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS`` or
    ``SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS``) that breaks the subset invariant
    fails loudly instead of silently diverging from
    ``simple_non_charging_dock.cpp``.
    """
    charging = set(SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS)
    non_charging = set(SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS)
    battery_only = {"use_battery_status", "charging_threshold"}
    assert non_charging == charging - battery_only, (
        f"SimpleNonChargingDock param set is not the charging dock minus "
        f"{battery_only}: missing={(charging - battery_only) - non_charging}, "
        f"unexpected={non_charging - (charging - battery_only)}"
    )
    # Defaults shared by both plugins must agree with the charging-dock source.
    for param, default in SIMPLE_NON_CHARGING_DOCK_SOURCE_DEFAULTS.items():
        assert SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS[param] == default, (
            f"'{param}' default differs between dock plugins: "
            f"charging={SIMPLE_CHARGING_DOCK_SOURCE_DEFAULTS[param]!r}, "
            f"non_charging={default!r}"
        )


# The node-level parameters the docking_server's ParameterHandler declares in
# source, mapped to the exact default each ``declare_or_get_parameter`` call
# uses, from nav2_docking/opennav_docking/src/parameter_handler.cpp (ROS 2 Jazzy).
# These are the server-wide docking parameters (as opposed to the pluginized dock
# params above or the ``controller.*`` approach-control params below), so they
# carry ``plugin: null`` and a bare, dot-free ``param`` name. The generic tests
# only verify a default matches its own declared type, which would let a silent
# edit of (for example) dock_approach_timeout from 30.0 to 3.0 pass. This table
# locks these defaults to source truth via
# ``test_docking_server_node_default_matches_source``, completing the docking
# coverage alongside the two dock-plugin tables and the controller table.
#
# ``dock_backwards`` is deliberately omitted: parameter_handler.cpp declares it
# with *no* default inside a try/except (it is deprecated in favour of the dock
# plugin's ``dock_direction``) and only reads it when the user supplies one, so
# there is no source-declared default to pin. Update this table only alongside a
# verified upstream change, citing the source line.
DOCKING_SERVER_NODE_SOURCE_DEFAULTS = {
    "controller_frequency": 50.0,
    "initial_perception_timeout": 5.0,
    "wait_charge_timeout": 5.0,
    "dock_approach_timeout": 30.0,
    "rotate_to_dock_timeout": 10.0,
    "undock_linear_tolerance": 0.05,
    "undock_angular_tolerance": 0.05,
    "max_retries": 3,
    "base_frame": "base_link",
    "fixed_frame": "odom",
    "dock_prestaging_tolerance": 0.5,
    "rotation_angular_tolerance": 0.05,
    "odom_topic": "odom",
    "odom_duration": 0.3,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in DOCKING_SERVER_NODE_SOURCE_DEFAULTS.items()],
)
def test_docking_server_node_default_matches_source(parsed_params, param, expected_default):
    """Each node-level docking_server param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift, for
    the server-wide docking parameters (``plugin: null``, dot-free name). Values are
    taken from ``parameter_handler.cpp``; see ``DOCKING_SERVER_NODE_SOURCE_DEFAULTS``.
    ``max_retries`` is an ``int`` and the rest are either ``double`` or ``string``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.plugin is None and p.param == param
    ]
    assert matches, (
        f"node-level docking_server param '{param}' is missing from the schema"
    )
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


# The full set of ``controller.*`` parameters the docking Controller declares in
# source, mapped to the exact default each ``declare_or_get_parameter`` call
# uses, from nav2_docking/opennav_docking/src/controller.cpp (ROS 2 Jazzy). The
# Controller is not a pluginized dock but a fixed sub-component of the
# docking_server, so these entries carry ``plugin: null``; the generic tests
# only verify a default matches its own declared type, which would let a silent
# edit of (for example) projection_time from 5.0 to 50.0 pass. This table locks
# the approach control law's defaults to source truth and, via
# ``test_docking_controller_param_set_matches_source``, forbids a dropped or
# hallucinated controller param. Update it only alongside a verified upstream
# change, citing the source line.
DOCKING_CONTROLLER_SOURCE_DEFAULTS = {
    "controller.k_phi": 3.0,
    "controller.k_delta": 2.0,
    "controller.beta": 0.4,
    "controller.lambda": 2.0,
    "controller.v_linear_min": 0.1,
    "controller.v_linear_max": 0.25,
    "controller.v_angular_max": 0.75,
    "controller.slowdown_radius": 0.25,
    "controller.deceleration_max": 2.5,
    "controller.rotate_to_heading_angular_vel": 1.0,
    "controller.rotate_to_heading_max_angular_accel": 3.2,
    "controller.use_collision_detection": True,
    "controller.costmap_topic": "local_costmap/costmap_raw",
    "controller.footprint_topic": "local_costmap/published_footprint",
    "controller.transform_tolerance": 0.1,
    "controller.projection_time": 5.0,
    "controller.simulation_time_step": 0.1,
    "controller.dock_collision_threshold": 0.3,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in DOCKING_CONTROLLER_SOURCE_DEFAULTS.items()],
)
def test_docking_controller_default_matches_source(parsed_params, param, expected_default):
    """Each docking Controller ``controller.*`` param must carry its source default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from ``controller.cpp``; see
    ``DOCKING_CONTROLLER_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.param == param
    ]
    assert matches, f"docking Controller param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_docking_controller_param_set_matches_source(parsed_params):
    """The schema's docking ``controller.*`` params must be exactly the source set.

    A missing entry means lost coverage; an extra entry means a hallucinated
    parameter that would never bind on a running node. Both are regressions this
    pins against ``DOCKING_CONTROLLER_SOURCE_DEFAULTS`` (from controller.cpp).
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "docking_server" and p.param.startswith("controller.")
    }
    expected = set(DOCKING_CONTROLLER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"docking Controller schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The set of docking ``controller.*`` params that are genuinely live-reconfigurable,
# taken from the ``Controller::updateParametersCallback`` if/else chain in
# nav2_docking/opennav_docking/src/controller.cpp (ROS 2 Jazzy). The callback only
# re-reads PARAMETER_DOUBLE values, and within the doubles it explicitly handles
# every ``controller.*`` double *except* ``transform_tolerance`` — so a runtime
# ``set`` of transform_tolerance is accepted but silently never applied, making it
# effectively static like the bool/string params (use_collision_detection,
# costmap_topic, footprint_topic). The schema's ``hot_reload`` flag is what the GUI
# uses to decide whether a change takes effect without a node restart, so a wrong
# flag here is a user-facing correctness bug (it would promise a live update that
# never happens). The generic hot_reload tests only check the field is a bool; this
# pins the actual true/false value of every docking controller param to the source
# callback. Update it only alongside a verified upstream change, citing the line.
DOCKING_CONTROLLER_HOT_RELOADABLE = {
    "controller.k_phi": True,
    "controller.k_delta": True,
    "controller.beta": True,
    "controller.lambda": True,
    "controller.v_linear_min": True,
    "controller.v_linear_max": True,
    "controller.v_angular_max": True,
    "controller.slowdown_radius": True,
    "controller.deceleration_max": True,
    "controller.rotate_to_heading_angular_vel": True,
    "controller.rotate_to_heading_max_angular_accel": True,
    "controller.use_collision_detection": False,
    "controller.costmap_topic": False,
    "controller.footprint_topic": False,
    "controller.transform_tolerance": False,
    "controller.projection_time": True,
    "controller.simulation_time_step": True,
    "controller.dock_collision_threshold": True,
}


@pytest.mark.parametrize(
    "param,expected_hot_reload",
    [pytest.param(p, h, id=p) for p, h in DOCKING_CONTROLLER_HOT_RELOADABLE.items()],
)
def test_docking_controller_hot_reload_matches_source(
    parsed_params, param, expected_hot_reload
):
    """Each docking ``controller.*`` param's ``hot_reload`` must match the callback.

    The dynamic-reconfigure callback in ``controller.cpp`` only re-applies a param
    if the name appears in its if/else chain. ``transform_tolerance`` is a double
    that is declared but *not* in that chain, so it is not live-reconfigurable
    despite being numeric; the bool and string params are likewise static. This
    locks each flag to that source truth so the GUI never promises a live update
    the node will not honor. See ``DOCKING_CONTROLLER_HOT_RELOADABLE``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.param == param
    ]
    assert matches, f"docking Controller param '{param}' is missing from the schema"
    actual = matches[0].hot_reload
    assert actual is expected_hot_reload, (
        f"'{param}' hot_reload is {actual!r}; source "
        f"updateParametersCallback implies {expected_hot_reload!r}"
    )


# Every docking ``controller.*`` double is subject to a non-negativity floor
# enforced by ``Controller::validateParameterUpdatesCallback`` in
# nav2_docking/opennav_docking/src/controller.cpp (ROS 2 Jazzy). That on-set
# callback walks every parameter whose name starts with ``controller.`` and, for
# any ``PARAMETER_DOUBLE``, rejects the update with ``result.successful = false``
# when ``parameter.as_double() < 0.0`` ("it should be >=0. Ignoring parameter
# update."). The check is unconditional across the doubles — unlike
# updateParametersCallback it does not single out any name — so the node will
# refuse a negative value for all of them, including ``transform_tolerance``
# (which is validated here even though it is not live-applied). The schema's
# ``range.min`` is what the GUI uses to clamp/validate user input, so a min below
# 0.0 (or a missing min) would let the GUI offer a value the node always rejects.
# This pins ``range.min == 0.0`` for each docking controller double to that source
# floor. The upper bounds are plugin/robot-specific and are intentionally not
# asserted here. Update only alongside a verified upstream change, citing the line.
DOCKING_CONTROLLER_NONNEGATIVE_DOUBLES = (
    "controller.k_phi",
    "controller.k_delta",
    "controller.beta",
    "controller.lambda",
    "controller.v_linear_min",
    "controller.v_linear_max",
    "controller.v_angular_max",
    "controller.slowdown_radius",
    "controller.deceleration_max",
    "controller.rotate_to_heading_angular_vel",
    "controller.rotate_to_heading_max_angular_accel",
    "controller.transform_tolerance",
    "controller.projection_time",
    "controller.simulation_time_step",
    "controller.dock_collision_threshold",
)


@pytest.mark.parametrize(
    "param",
    [pytest.param(p, id=p) for p in DOCKING_CONTROLLER_NONNEGATIVE_DOUBLES],
)
def test_docking_controller_double_min_is_nonnegative(parsed_params, param):
    """Each docking ``controller.*`` double must carry a ``range.min`` of 0.0.

    ``validateParameterUpdatesCallback`` in ``controller.cpp`` rejects any
    ``controller.*`` double set below 0.0, so the schema must advertise that floor
    for the GUI to clamp input correctly. The generic range tests only check
    ``min < max`` and that the default sits inside the range; neither pins the min
    to the source-enforced 0.0. See ``DOCKING_CONTROLLER_NONNEGATIVE_DOUBLES``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and p.param == param
    ]
    assert matches, f"docking Controller param '{param}' is missing from the schema"
    defn = matches[0]
    assert defn.type == "double", (
        f"'{param}' is type {defn.type!r}; source declares a double"
    )
    assert defn.range is not None and defn.range.min is not None, (
        f"'{param}' has no range.min; source validateParameterUpdatesCallback "
        f"enforces a >= 0.0 floor"
    )
    assert abs(defn.range.min - 0.0) < 1e-9, (
        f"'{param}' range.min is {defn.range.min!r}; source "
        f"validateParameterUpdatesCallback rejects values < 0.0"
    )


# The docking_server's own (non-plugin, non-``controller.*``) parameters, mapped
# to the exact default each ``declare_or_get_parameter`` call uses in
# nav2_docking/opennav_docking/src/parameter_handler.cpp (ROS 2 Jazzy). These
# are the server-level timeouts, tolerances and frames shared across every dock
# plugin, so a silent default drift here affects all docking behaviour. The
# generic ``test_numeric_default_within_range`` only checks a default sits in
# its own declared range, which would let an edit of (for example)
# dock_approach_timeout from 30.0 to 3.0 pass. This table locks these defaults
# to source truth. Scope is deliberately limited to parameter_handler.cpp;
# other top-level docking_server params (dock_plugins, docks, dock_database,
# navigator_bt_xml, dock_backwards) are declared in different source files and
# are not asserted here, so no param-set equality test accompanies this table.
# Update it only alongside a verified upstream change, citing the source line.
DOCKING_SERVER_SOURCE_DEFAULTS = {
    "controller_frequency": 50.0,
    "initial_perception_timeout": 5.0,
    "wait_charge_timeout": 5.0,
    "dock_approach_timeout": 30.0,
    "rotate_to_dock_timeout": 10.0,
    "undock_linear_tolerance": 0.05,
    "undock_angular_tolerance": 0.05,
    "max_retries": 3,
    "base_frame": "base_link",
    "fixed_frame": "odom",
    "dock_prestaging_tolerance": 0.5,
    "rotation_angular_tolerance": 0.05,
    "odom_topic": "odom",
    "odom_duration": 0.3,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in DOCKING_SERVER_SOURCE_DEFAULTS.items()],
)
def test_docking_server_default_matches_source(parsed_params, param, expected_default):
    """Each docking_server top-level param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from ``parameter_handler.cpp``; see
    ``DOCKING_SERVER_SOURCE_DEFAULTS``. Only the server's own (non-plugin,
    non-``controller.*``) parameters are matched.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server"
        and not p.plugin
        and not p.param.startswith("controller.")
        and p.param == param
    ]
    assert matches, f"docking_server param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, int):
        assert actual == expected_default and not isinstance(actual, bool), (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_docking_server_navigator_bt_xml_default_matches_source(parsed_params):
    """``navigator_bt_xml`` must carry its empty-string source default.

    This top-level docking_server parameter is declared by the docking Navigator
    (``nav2_docking/opennav_docking/src/navigator.cpp``:
    ``declare_or_get_parameter("navigator_bt_xml", std::string(""))``), not by
    ``parameter_handler.cpp``, so it falls outside
    ``DOCKING_SERVER_SOURCE_DEFAULTS`` and nothing else pins its value. An empty
    string means "use the server's default navigate-to-pose behavior tree"; a
    silent edit to a non-empty default would make the GUI advertise a bogus BT
    path. This locks the default to source truth.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server"
        and not p.plugin
        and p.param == "navigator_bt_xml"
    ]
    assert matches, "docking_server param 'navigator_bt_xml' is missing from the schema"
    assert matches[0].default == "", (
        f"'navigator_bt_xml' default is {matches[0].default!r}; "
        f"source (navigator.cpp) declares an empty string"
    )


# The docking_server's own (non-dotted) double parameters are each subject to a
# lower-bound floor enforced on *set* by ``ParameterHandler::validateParameterUpdatesCallback``
# in nav2_docking/opennav_docking/src/parameter_handler.cpp (ROS 2 Jazzy). That
# on-set callback skips any dotted (plugin/``controller.``) name and then, for
# every remaining ``PARAMETER_DOUBLE``, rejects the update with
# ``result.successful = false`` when the value falls below its floor:
#   - ``controller_frequency`` is special-cased to require ``> 0.0`` ("it should
#     be >0", line 80) — a strictly-positive floor, since it is used as a rate
#     divisor (``1.0 / controller_frequency`` in docking_server.cpp);
#   - every other server-level double hits the generic ``< 0.0`` branch ("it
#     should be >=0", line 86), a non-negativity floor.
# The schema's ``range.min`` is what the GUI uses to clamp/validate user input, so
# a min below the source floor (or a missing min) would let the GUI offer a value
# the node always rejects. This is the server-level mirror of
# ``DOCKING_CONTROLLER_NONNEGATIVE_DOUBLES`` (which pins the ``controller.*``
# doubles): ``True`` means the floor is strictly positive (min > 0.0), ``False``
# means non-negative (min >= 0.0). Upper bounds are robot/deployment-specific and
# are intentionally not asserted here. Update only alongside a verified upstream
# change, citing the source line.
DOCKING_SERVER_DOUBLE_FLOORS = {
    "controller_frequency": True,
    "initial_perception_timeout": False,
    "wait_charge_timeout": False,
    "dock_approach_timeout": False,
    "rotate_to_dock_timeout": False,
    "undock_linear_tolerance": False,
    "undock_angular_tolerance": False,
    "dock_prestaging_tolerance": False,
    "rotation_angular_tolerance": False,
    "odom_duration": False,
}


@pytest.mark.parametrize(
    "param,strictly_positive",
    [pytest.param(p, sp, id=p) for p, sp in DOCKING_SERVER_DOUBLE_FLOORS.items()],
)
def test_docking_server_double_min_matches_source_floor(
    parsed_params, param, strictly_positive
):
    """Each docking_server own double must carry a ``range.min`` at its source floor.

    ``validateParameterUpdatesCallback`` in the docking_server's
    ``parameter_handler.cpp`` rejects a non-dotted ``controller_frequency`` set to
    ``<= 0.0`` and any other non-dotted double set to ``< 0.0``, so the schema must
    advertise that floor for the GUI to clamp input correctly. The generic range
    tests only check ``min < max`` and that the default sits inside the range;
    neither pins the min to the source-enforced floor. A strictly-positive param
    (``controller_frequency``) must have ``range.min > 0.0`` — a zero min would let
    the GUI offer the one value the node refuses — while the rest need only a
    non-negative min. See ``DOCKING_SERVER_DOUBLE_FLOORS``; this mirrors
    ``test_docking_controller_double_min_is_nonnegative`` for the server level.
    """
    matches = [
        p for p in parsed_params
        if p.node == "docking_server" and not p.plugin and p.param == param
    ]
    assert matches, f"docking_server param '{param}' is missing from the schema"
    defn = matches[0]
    assert defn.type == "double", (
        f"'{param}' is type {defn.type!r}; source declares a double"
    )
    assert defn.range is not None and defn.range.min is not None, (
        f"'{param}' has no range.min; source validateParameterUpdatesCallback "
        f"enforces a {'> 0.0' if strictly_positive else '>= 0.0'} floor"
    )
    if strictly_positive:
        assert defn.range.min > 0.0, (
            f"'{param}' range.min is {defn.range.min!r}; source "
            f"validateParameterUpdatesCallback rejects values <= 0.0, so the GUI "
            f"floor must be strictly positive"
        )
    else:
        assert defn.range.min >= 0.0, (
            f"'{param}' range.min is {defn.range.min!r}; source "
            f"validateParameterUpdatesCallback rejects values < 0.0"
        )


# The following_server's own (non-plugin, non-``controller.*``) parameters,
# mapped to the exact default each ``declare_or_get_parameter`` call uses in
# nav2_following/opennav_following/src/parameter_handler.cpp. The following_server
# is the second lifecycle node (alongside docking_server) that hosts the reused
# opennav_docking Controller, and its own server-level timeouts, tolerances,
# frames and search behaviour are declared together in this one handler. The
# generic ``test_numeric_default_within_range`` only checks a default sits in its
# own declared range, which would let a silent edit of (for example)
# detection_timeout from 2.0 to 20.0 pass. This table locks these defaults to
# source truth. Scope is deliberately limited to the server's own parameters:
# the node's ``controller.*`` entries are carried with a bare ``param`` leaf plus
# an explicit ``ros2_name`` (e.g. ``k_phi`` -> ``controller.k_phi``) and are
# pinned for the docking Controller in ``DOCKING_CONTROLLER_SOURCE_DEFAULTS``, so
# no param-set equality test accompanies this table. ``controller.use_collision_detection``
# is likewise a controller-namespaced parameter (declared here but under the
# ``controller.`` prefix) and is intentionally excluded. ``search_angle`` is
# declared as ``M_PI_2`` (half pi) in source. Update it only alongside a verified
# upstream change, citing the source line.
FOLLOWING_SERVER_SOURCE_DEFAULTS = {
    "controller_frequency": 50.0,
    "detection_timeout": 2.0,
    "rotate_to_object_timeout": 10.0,
    "static_object_timeout": -1.0,
    "linear_tolerance": 0.15,
    "angular_tolerance": 0.15,
    "max_retries": 3,
    "base_frame": "base_link",
    "fixed_frame": "odom",
    "desired_distance": 1.0,
    "skip_orientation": True,
    "search_by_rotating": False,
    "search_angle": math.pi / 2.0,
    "transform_tolerance": 0.1,
    "odom_topic": "odom",
    "odom_duration": 0.3,
    "filter_coef": 0.1,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in FOLLOWING_SERVER_SOURCE_DEFAULTS.items()],
)
def test_following_server_default_matches_source(parsed_params, param, expected_default):
    """Each following_server own param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from the following_server's ``parameter_handler.cpp``; see
    ``FOLLOWING_SERVER_SOURCE_DEFAULTS``. Only the server's own (non-plugin,
    non-``controller.*``) parameters are matched; the node's controller params are
    pinned by ``DOCKING_CONTROLLER_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "following_server"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"following_server param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, int):
        assert actual == expected_default and not isinstance(actual, bool), (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_following_server_param_set_matches_source(parsed_params):
    """The following_server's own params must be exactly the source set.

    Companion to ``test_following_server_default_matches_source``: the defaults
    test pins each *present* value but would stay green if a server-level param
    were dropped (lost coverage) or an extra one hallucinated (a key that never
    binds on a running node). This asserts set equality against
    ``FOLLOWING_SERVER_SOURCE_DEFAULTS`` (from the following_server's
    ``parameter_handler.cpp``), mirroring
    ``test_docking_controller_param_set_matches_source``.

    Scope matches the defaults table: only the server's own parameters. The
    node's controller params are carried with a bare ``param`` leaf plus an
    explicit ``controller.*`` ``ros2_name`` (pinned by
    ``DOCKING_CONTROLLER_SOURCE_DEFAULTS``), and ``use_collision_detection`` is
    declared under the ``controller.`` prefix too
    (``parameter_handler.cpp``: ``declare_or_get_parameter(
    "controller.use_collision_detection", false)``); all of these resolve to a
    ``controller.*`` effective ``ros2_name`` and are excluded here. The filter is
    therefore on the effective ``ros2_name`` prefix, not the display ``param``.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "following_server"
        and not p.plugin
        and not p.ros2_name.startswith("controller.")
    }
    expected = set(FOLLOWING_SERVER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"following_server own schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The full set of parameters the velocity_smoother declares in source, mapped to
# the exact default each ``declare_or_get_parameter`` call uses, from
# nav2_velocity_smoother/src/velocity_smoother.cpp (ROS 2 Jazzy). The
# velocity_smoother is a plain lifecycle node with no plugins, so every entry is
# one of its own params (``plugin: null``). The generic tests only check that a
# default matches its own declared ``type``, so a silent edit of (for example)
# ``smoothing_frequency`` from 20.0 to 200.0, or a sign flip in the
# ``max_decel`` vector, would pass. This table locks each default to source truth
# and, via ``test_velocity_smoother_param_set_matches_source``, forbids a dropped
# or hallucinated key. The per-axis vectors are [x, y, theta].
VELOCITY_SMOOTHER_SOURCE_DEFAULTS = {
    "smoothing_frequency": 20.0,
    "feedback": "OPEN_LOOP",
    "scale_velocities": False,
    "max_velocity": [0.50, 0.0, 2.5],
    "min_velocity": [-0.50, 0.0, -2.5],
    "max_accel": [2.5, 0.0, 3.2],
    "max_decel": [-2.5, 0.0, -3.2],
    "odom_topic": "odom",
    "odom_duration": 0.1,
    "deadband_velocity": [0.0, 0.0, 0.0],
    "velocity_timeout": 1.0,
    "use_realtime_priority": False,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in VELOCITY_SMOOTHER_SOURCE_DEFAULTS.items()],
)
def test_velocity_smoother_default_matches_source(parsed_params, param, expected_default):
    """Each velocity_smoother param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from the velocity_smoother's ``configure()`` in
    ``nav2_velocity_smoother/src/velocity_smoother.cpp``; see
    ``VELOCITY_SMOOTHER_SOURCE_DEFAULTS``. The node has no plugins, so every param
    is one of its own.
    """
    matches = [
        p for p in parsed_params
        if p.node == "velocity_smoother"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"velocity_smoother param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, list):
        assert isinstance(actual, list) and len(actual) == len(expected_default), (
            f"'{param}' default {actual!r} is not a {len(expected_default)}-element "
            f"list (source declares {expected_default!r})"
        )
        for a, e in zip(actual, expected_default):
            assert abs(a - e) < 1e-9, (
                f"'{param}' default is {actual!r}; source declares {expected_default!r}"
            )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_velocity_smoother_param_set_matches_source(parsed_params):
    """The velocity_smoother's params must be exactly the source set.

    Companion to ``test_velocity_smoother_default_matches_source``: the defaults
    test pins each *present* value but would stay green if a param were dropped
    (lost coverage) or an extra one hallucinated (a key that never binds on a
    running node). This asserts set equality against
    ``VELOCITY_SMOOTHER_SOURCE_DEFAULTS`` (from the velocity_smoother's
    ``velocity_smoother.cpp``), mirroring
    ``test_following_server_param_set_matches_source``.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "velocity_smoother"
        and not p.plugin
    }
    expected = set(VELOCITY_SMOOTHER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"velocity_smoother schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The collision_monitor's own scalar parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in
# nav2_collision_monitor/src/collision_monitor_node.cpp (ROS 2 Jazzy). The
# collision_monitor is a safety node that gates the robot's velocity command, so
# a silent default drift here (e.g. a longer ``source_timeout`` that keeps acting
# on stale sensor data, or a flipped ``base_shift_correction``) is a safety-
# relevant correctness bug. The generic tests only check a default matches its own
# declared ``type``, which would let an edit of (for example) ``source_timeout``
# from 2.0 to 20.0 pass. This table locks each scalar default to source truth and,
# via ``test_collision_monitor_param_set_matches_source``, forbids a dropped or
# hallucinated scalar key. The two required list parameters ``polygons`` and
# ``observation_sources`` are declared with ``declare_or_get_parameter<std::vector
# <std::string>>`` and carry *no* source default (they must be provided by the
# user), so they are intentionally excluded from this table and from the scalar
# param-set check. Update it only alongside a verified upstream change, citing the
# source line.
COLLISION_MONITOR_SOURCE_DEFAULTS = {
    "use_realtime_priority": False,
    "enabled": True,
    "cmd_vel_in_topic": "cmd_vel_smoothed",
    "cmd_vel_out_topic": "cmd_vel",
    "state_topic": "",
    "base_frame_id": "base_footprint",
    "odom_frame_id": "odom",
    "transform_tolerance": 0.1,
    "source_timeout": 2.0,
    "base_shift_correction": True,
    "stop_pub_timeout": 1.0,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in COLLISION_MONITOR_SOURCE_DEFAULTS.items()],
)
def test_collision_monitor_default_matches_source(parsed_params, param, expected_default):
    """Each collision_monitor scalar param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from the node's ``getParameters()`` in
    ``nav2_collision_monitor/src/collision_monitor_node.cpp``; see
    ``COLLISION_MONITOR_SOURCE_DEFAULTS``. The required list params ``polygons``
    and ``observation_sources`` have no source default and are excluded.
    """
    matches = [
        p for p in parsed_params
        if p.node == "collision_monitor"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"collision_monitor param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_collision_monitor_param_set_matches_source(parsed_params):
    """The collision_monitor's scalar params must be exactly the source set.

    Companion to ``test_collision_monitor_default_matches_source``: the defaults
    test pins each *present* value but would stay green if a scalar param were
    dropped (lost coverage) or an extra one hallucinated (a key that never binds on
    a running node). This asserts set equality against
    ``COLLISION_MONITOR_SOURCE_DEFAULTS`` (from ``collision_monitor_node.cpp``) over
    the node's own non-list params, mirroring
    ``test_velocity_smoother_param_set_matches_source``. The ``string_array`` params
    ``polygons`` and ``observation_sources`` are the node's required user-supplied
    lists (no source default) and are excluded from this scalar check.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "collision_monitor"
        and not p.plugin
        and p.type != "string_array"
    }
    expected = set(COLLISION_MONITOR_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"collision_monitor scalar schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The collision_detector's own scalar parameters, mapped to the exact default
# each ``declare_or_get_parameter`` call uses in ``getParameters()`` in
# nav2_collision_monitor/src/collision_detector_node.cpp (ROS 2 Jazzy). The
# detector is the collision_monitor's lighter sibling: it only publishes a
# detection state and does *not* gate the velocity command, so it has none of
# the monitor's cmd_vel plumbing (``cmd_vel_in_topic``/``cmd_vel_out_topic``/
# ``state_topic``/``stop_pub_timeout``), nor ``enabled`` or
# ``use_realtime_priority``. Its own scalar set is therefore exactly the six
# keys below. A copy-paste of the monitor's table here would hallucinate keys
# that never bind on a running detector node, which the companion param-set
# test forbids. The ``string_array`` params ``polygons`` and
# ``observation_sources`` are the node's required user-supplied lists (no source
# default) and are excluded from the scalar check.
COLLISION_DETECTOR_SOURCE_DEFAULTS = {
    "frequency": 10.0,
    "base_frame_id": "base_footprint",
    "odom_frame_id": "odom",
    "transform_tolerance": 0.1,
    "source_timeout": 2.0,
    "base_shift_correction": True,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in COLLISION_DETECTOR_SOURCE_DEFAULTS.items()],
)
def test_collision_detector_default_matches_source(parsed_params, param, expected_default):
    """Each collision_detector scalar param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from the node's ``getParameters()`` in
    ``nav2_collision_monitor/src/collision_detector_node.cpp``; see
    ``COLLISION_DETECTOR_SOURCE_DEFAULTS``. The required list params ``polygons``
    and ``observation_sources`` have no source default and are excluded.
    """
    matches = [
        p for p in parsed_params
        if p.node == "collision_detector"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"collision_detector param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_collision_detector_param_set_matches_source(parsed_params):
    """The collision_detector's scalar params must be exactly the source set.

    Companion to ``test_collision_detector_default_matches_source``: the defaults
    test pins each *present* value but would stay green if a scalar param were
    dropped (lost coverage) or an extra one hallucinated (a key that never binds on
    a running node). This asserts set equality against
    ``COLLISION_DETECTOR_SOURCE_DEFAULTS`` (from ``collision_detector_node.cpp``)
    over the node's own non-list params, mirroring
    ``test_collision_monitor_param_set_matches_source``. The ``string_array`` params
    ``polygons`` and ``observation_sources`` are the node's required user-supplied
    lists (no source default) and are excluded from this scalar check.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "collision_detector"
        and not p.plugin
        and p.type != "string_array"
    }
    expected = set(COLLISION_DETECTOR_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"collision_detector scalar schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The loopback_simulator's parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in ``configure()`` in
# nav2_loopback_sim/src/loopback_simulator.cpp (ROS 2 Jazzy). The loopback
# simulator is a lightweight kinematic stand-in for Gazebo: it echoes commanded
# velocity as perfect odometry and raytraces the static map into a synthetic
# laser scan, so its parameters are all plain node declares with no plugins and
# no required user-supplied lists. Two defaults are easy to get subtly wrong and
# are pinned here against source truth: ``odom_publish_dur`` defaults to the
# *runtime value of* ``update_duration`` (the C++ passes ``update_dur_`` as the
# fallback, i.e. 0.01, not a literal of its own), and ``scan_angle_min`` /
# ``scan_angle_max`` default to ``-M_PI`` / ``M_PI`` — the full-precision
# ``math.pi``, not a rounded ``3.14159``. The generic tests only check a default
# matches its declared ``type``, so an edit of (for example) ``scan_range_max``
# from 30.0 to 300.0 would pass; this table locks each default to source and,
# via ``test_loopback_simulator_param_set_matches_source``, forbids a dropped or
# hallucinated key. Note the param name ``scan_use_inf`` (bound to the C++
# ``use_inf_`` member) — the name, not the member, is what a running node reports.
LOOPBACK_SIMULATOR_SOURCE_DEFAULTS = {
    "update_duration": 0.01,
    "base_frame_id": "base_footprint",
    "map_frame_id": "map",
    "odom_frame_id": "odom",
    "scan_frame_id": "base_scan",
    "odom_publish_dur": 0.01,
    "scan_publish_dur": 0.1,
    "publish_map_odom_tf": True,
    "scan_range_min": 0.05,
    "scan_range_max": 30.0,
    "scan_angle_min": -math.pi,
    "scan_angle_max": math.pi,
    "scan_angle_increment": 0.0261,
    "scan_use_inf": True,
    "scan_noise_std": 0.01,
    "publish_scan": True,
    "publish_clock": True,
    "speed_factor": 1.0,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in LOOPBACK_SIMULATOR_SOURCE_DEFAULTS.items()],
)
def test_loopback_simulator_default_matches_source(parsed_params, param, expected_default):
    """Each loopback_simulator param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from the node's ``configure()`` in
    ``nav2_loopback_sim/src/loopback_simulator.cpp``; see
    ``LOOPBACK_SIMULATOR_SOURCE_DEFAULTS``. ``scan_angle_min``/``scan_angle_max``
    are compared against the full-precision ``math.pi`` (not a rounded literal).
    """
    matches = [
        p for p in parsed_params
        if p.node == "loopback_simulator"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"loopback_simulator param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_loopback_simulator_param_set_matches_source(parsed_params):
    """The loopback_simulator's params must be exactly the source set.

    Companion to ``test_loopback_simulator_default_matches_source``: the defaults
    test pins each *present* value but would stay green if a param were dropped
    (lost coverage) or an extra one hallucinated (a key that never binds on a
    running node). This asserts set equality against
    ``LOOPBACK_SIMULATOR_SOURCE_DEFAULTS`` (from ``loopback_simulator.cpp``) over
    the node's own params, mirroring
    ``test_collision_detector_param_set_matches_source``. The node declares no
    plugins and no required user-supplied lists, so every one of its parameters is
    covered by the table.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "loopback_simulator"
        and not p.plugin
    }
    expected = set(LOOPBACK_SIMULATOR_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"loopback_simulator schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The smoother_server's own scalar parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in on_configure() in
# nav2_smoother/src/nav2_smoother.cpp (ROS 2 Jazzy). These are the collision
# checker's wiring: ``costmap_topic``/``footprint_topic`` default to the *global*
# costmap (unlike the local-costmap defaults used by the docking controller and
# the controller_server's own plugins), and ``robot_base_frame`` defaults to
# ``base_link`` rather than the ``base_footprint`` seen elsewhere, so a copy-paste
# of a sibling node's default here would silently point the smoother at the wrong
# frame or topic. The generic tests only check a default matches its declared
# ``type``, which would let an edit of (for example) ``transform_tolerance`` from
# 0.1 to 1.0 pass. This table locks each scalar default to source truth and, via
# ``test_smoother_server_param_set_matches_source``, forbids a dropped or
# hallucinated scalar key. The ``string_array`` param ``smoother_plugins`` carries
# a source default (``["simple_smoother"]``) but is the plugin-list parameter and
# is excluded from the scalar set check. Update it only alongside a verified
# upstream change, citing the source line.
SMOOTHER_SERVER_SOURCE_DEFAULTS = {
    "costmap_topic": "global_costmap/costmap_raw",
    "footprint_topic": "global_costmap/published_footprint",
    "robot_base_frame": "base_link",
    "transform_tolerance": 0.1,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in SMOOTHER_SERVER_SOURCE_DEFAULTS.items()],
)
def test_smoother_server_default_matches_source(parsed_params, param, expected_default):
    """Each smoother_server scalar param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    Values are taken from ``SmootherServer::on_configure()`` in
    ``nav2_smoother/src/nav2_smoother.cpp``; see ``SMOOTHER_SERVER_SOURCE_DEFAULTS``.
    The plugin-list param ``smoother_plugins`` is covered separately.
    """
    matches = [
        p for p in parsed_params
        if p.node == "smoother_server"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"smoother_server param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_smoother_server_param_set_matches_source(parsed_params):
    """The smoother_server's scalar params must be exactly the source set.

    Companion to ``test_smoother_server_default_matches_source``: the defaults test
    pins each *present* value but would stay green if a scalar param were dropped
    (lost coverage) or an extra one hallucinated (a key that never binds on a
    running node). This asserts set equality against
    ``SMOOTHER_SERVER_SOURCE_DEFAULTS`` (from ``nav2_smoother.cpp``) over the node's
    own non-list params, mirroring ``test_collision_monitor_param_set_matches_source``.
    The ``string_array`` param ``smoother_plugins`` is the node's plugin list and is
    excluded from this scalar check.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "smoother_server"
        and not p.plugin
        and p.type != "string_array"
    }
    expected = set(SMOOTHER_SERVER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"smoother_server scalar schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# route_server's own (non-plugin) scalar parameters and their source-declared
# defaults. The route server composes several internal components, so these are
# sourced from the files that actually declare each one in Nav2:
#   - route_server.cpp:       route_frame, base_frame, max_planning_time, costmap_topic
#   - route_tracker.cpp:      radius_to_achieve_node, boundary_radius_to_achieve_node,
#                             tracker_update_rate, aggregate_blocked_ids
#   - goal_intent_extractor.cpp: prune_goal, max_prune_dist_from_edge,
#                             min_prune_dist_from_goal, min_prune_dist_from_start,
#                             enable_nn_search, max_nn_search_iterations, num_nearest_nodes
#   - route_planner.cpp:      max_iterations
#   - graph_loader.cpp:       graph_filepath, graph_file_loader
#   - graph_saver.cpp:        graph_file_saver
#   - path_converter.cpp:     path_density, smoothing_radius, smoothing_angle_threshold,
#                             smooth_corners
# The two plugin-list params (edge_cost_functions, operations) are string_array
# selectors for the edge-scorer/route-operation plugins and are covered separately.
ROUTE_SERVER_SOURCE_DEFAULTS = {
    "route_frame": "map",
    "base_frame": "base_link",
    "max_planning_time": 2.0,
    "costmap_topic": "global_costmap/costmap_raw",
    "radius_to_achieve_node": 2.0,
    "boundary_radius_to_achieve_node": 1.0,
    "tracker_update_rate": 50.0,
    "aggregate_blocked_ids": False,
    "prune_goal": True,
    "max_prune_dist_from_edge": 8.0,
    "min_prune_dist_from_goal": 0.15,
    "min_prune_dist_from_start": 0.10,
    "enable_nn_search": True,
    "max_nn_search_iterations": 10000,
    "num_nearest_nodes": 5,
    "max_iterations": 0,
    "graph_filepath": "",
    "graph_file_loader": "GeoJsonGraphFileLoader",
    "graph_file_saver": "GeoJsonGraphFileSaver",
    "path_density": 0.05,
    "smoothing_radius": 1.0,
    "smoothing_angle_threshold": 2.9,
    "smooth_corners": False,
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in ROUTE_SERVER_SOURCE_DEFAULTS.items()],
)
def test_route_server_default_matches_source(parsed_params, param, expected_default):
    """Each route_server scalar param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift. The
    route server is assembled from several internal components, so the values are
    taken from the file that declares each one (see ``ROUTE_SERVER_SOURCE_DEFAULTS``
    for the per-param ``nav2_route/src`` source mapping). The ``string_array``
    plugin-list params ``edge_cost_functions`` and ``operations`` are covered
    separately.
    """
    matches = [
        p for p in parsed_params
        if p.node == "route_server"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"route_server param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, int):
        assert isinstance(actual, int) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not an int (source declares an int)"
        )
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_route_server_param_set_matches_source(parsed_params):
    """The route_server's scalar params must be exactly the source set.

    Companion to ``test_route_server_default_matches_source``: the defaults test
    pins each *present* value but would stay green if a scalar param were dropped
    (lost coverage) or an extra one hallucinated (a key that never binds on a
    running node). This asserts set equality against
    ``ROUTE_SERVER_SOURCE_DEFAULTS`` over the node's own non-list params, mirroring
    ``test_smoother_server_param_set_matches_source``. The two ``string_array``
    plugin-list params (``edge_cost_functions``, ``operations``) are excluded from
    this scalar check.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "route_server"
        and not p.plugin
        and p.type != "string_array"
    }
    expected = set(ROUTE_SERVER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"route_server scalar schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The map_saver's own parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in on_configure() in
# nav2_map_server/src/map_saver/map_saver.cpp (ROS 2 Jazzy). map_saver is a plain
# lifecycle node — it hosts no pluginized sub-objects and takes no required
# user-supplied lists, so every one of its parameters is a flat node declare and
# is covered by this table. Four are declared directly in map_saver.cpp:
#   - save_map_timeout            (line 65, default 2.0, seconds)
#   - free_thresh_default         (line 67, default 0.25)
#   - occupied_thresh_default     (line 69, default 0.65)
#   - map_subscribe_transient_local (line 71, default true)
# ``introspection_mode`` is not declared in map_saver.cpp; it is added
# automatically for every nav2 service server by ``nav2::setIntrospectionMode``
# (nav2_ros_common/include/nav2_ros_common/node_utils.hpp:402,
# ``declare_parameter("introspection_mode", rclcpp::ParameterValue("disabled"))``)
# because map_saver exposes the SaveMap service. The generic tests only verify a
# default matches its declared ``type``, which would let a silent edit of (for
# example) occupied_thresh_default from 0.65 to 6.5 pass. This table locks each
# default to source truth and, via ``test_map_saver_param_set_matches_source``,
# forbids a dropped or hallucinated key. Update it only alongside a verified
# upstream change, citing the source line.
MAP_SAVER_SOURCE_DEFAULTS = {
    "save_map_timeout": 2.0,
    "free_thresh_default": 0.25,
    "occupied_thresh_default": 0.65,
    "map_subscribe_transient_local": True,
    "introspection_mode": "disabled",
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in MAP_SAVER_SOURCE_DEFAULTS.items()],
)
def test_map_saver_default_matches_source(parsed_params, param, expected_default):
    """Each map_saver param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    The threshold/timeout defaults are taken from the node's ``on_configure()`` in
    ``nav2_map_server/src/map_saver/map_saver.cpp`` and ``introspection_mode`` from
    the shared ``nav2::setIntrospectionMode`` helper; see
    ``MAP_SAVER_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "map_saver"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"map_saver param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_map_saver_param_set_matches_source(parsed_params):
    """The map_saver's params must be exactly the source set.

    Companion to ``test_map_saver_default_matches_source``: the defaults test pins
    each *present* value but would stay green if a param were dropped (lost
    coverage) or an extra one hallucinated (a key that never binds on a running
    node). This asserts set equality against ``MAP_SAVER_SOURCE_DEFAULTS`` over the
    node's own params, mirroring ``test_loopback_simulator_param_set_matches_source``.
    map_saver declares no plugins and no required user-supplied lists, so every one
    of its parameters is covered by the table.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "map_saver"
        and not p.plugin
    }
    expected = set(MAP_SAVER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"map_saver schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The waypoint_follower's own parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in
# nav2_waypoint_follower/src/parameter_handler.cpp (ROS 2 Jazzy). The
# waypoint_follower drives the robot through a list of goals and runs a task
# executor plugin at each one; the generic tests only check a default matches its
# own declared ``type``, so a silent edit of (for example) ``loop_rate`` from 20
# to 2 (sluggish goal cycling) or a flip of ``stop_on_failure`` would pass. This
# table locks each own default to source truth and, via
# ``test_waypoint_follower_param_set_matches_source``, forbids a dropped or
# hallucinated key. The four scalar params come from ``parameter_handler.cpp``;
# ``introspection_mode`` is the shared base-node param from the
# ``nav2::setIntrospectionMode`` helper (nav2_ros_common/node_utils.hpp, default
# "disabled"), mirroring how ``MAP_SAVER_SOURCE_DEFAULTS`` includes it. The task
# executor's per-plugin params (``wait_at_waypoint.*`` etc.) carry a non-null
# ``plugin`` and are excluded. Update it only alongside a verified upstream
# change, citing the source line.
WAYPOINT_FOLLOWER_SOURCE_DEFAULTS = {
    "stop_on_failure": True,
    "loop_rate": 20,
    "waypoint_task_executor_plugin": "wait_at_waypoint",
    "global_frame_id": "map",
    "introspection_mode": "disabled",
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in WAYPOINT_FOLLOWER_SOURCE_DEFAULTS.items()],
)
def test_waypoint_follower_default_matches_source(parsed_params, param, expected_default):
    """Each waypoint_follower own param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    The four scalar defaults are taken from the node's ``ParameterHandler`` in
    ``nav2_waypoint_follower/src/parameter_handler.cpp`` and ``introspection_mode``
    from the shared ``nav2::setIntrospectionMode`` helper; see
    ``WAYPOINT_FOLLOWER_SOURCE_DEFAULTS``. The task executor plugin params
    (``plugin`` non-null) are excluded.
    """
    matches = [
        p for p in parsed_params
        if p.node == "waypoint_follower"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"waypoint_follower param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, int):
        assert isinstance(actual, int) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not an int (source declares an int)"
        )
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_waypoint_follower_param_set_matches_source(parsed_params):
    """The waypoint_follower's own params must be exactly the source set.

    Companion to ``test_waypoint_follower_default_matches_source``: the defaults
    test pins each *present* value but would stay green if an own param were
    dropped (lost coverage) or an extra one hallucinated (a key that never binds
    on a running node). This asserts set equality against
    ``WAYPOINT_FOLLOWER_SOURCE_DEFAULTS`` over the node's own (non-plugin) params,
    mirroring ``test_map_saver_param_set_matches_source``. The task executor's
    per-plugin params (``wait_at_waypoint.*``, ``photo_at_waypoint.*``,
    ``input_at_waypoint.*``) carry a non-null ``plugin`` and are excluded.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "waypoint_follower"
        and not p.plugin
    }
    expected = set(WAYPOINT_FOLLOWER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"waypoint_follower own schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# The map_server's own parameters, mapped to the exact default each
# ``declare_or_get_parameter`` call uses in
# nav2_map_server/src/map_server/map_server.cpp (ROS 2 Jazzy). The map_server
# publishes a static occupancy grid loaded from a YAML file; the generic tests
# only check a default matches its own declared ``type``, so a silent edit of
# (for example) ``topic_name`` from "map" to "" or ``frame_id`` away from "map"
# would pass. This table locks each own default to source truth and, via
# ``test_map_server_param_set_matches_source``, forbids a dropped or hallucinated
# key. ``yaml_filename``, ``topic_name`` and ``frame_id`` come from the node's
# ``on_configure()``; ``introspection_mode`` is the shared base-node param from
# the ``nav2::setIntrospectionMode`` helper (nav2_ros_common/node_utils.hpp,
# default "disabled"), mirroring how ``MAP_SAVER_SOURCE_DEFAULTS`` includes it.
# map_server declares no plugins. Update it only alongside a verified upstream
# change, citing the source line.
MAP_SERVER_SOURCE_DEFAULTS = {
    "yaml_filename": "",
    "topic_name": "map",
    "frame_id": "map",
    "introspection_mode": "disabled",
}


@pytest.mark.parametrize(
    "param,expected_default",
    [pytest.param(p, d, id=p) for p, d in MAP_SERVER_SOURCE_DEFAULTS.items()],
)
def test_map_server_default_matches_source(parsed_params, param, expected_default):
    """Each map_server own param must carry its source-declared default.

    Guards the schema's most important correctness property — the default value a
    user sees for a parameter they have not overridden — against silent drift.
    ``yaml_filename`` (empty), ``topic_name`` ("map") and ``frame_id`` ("map") are
    taken from the node's ``on_configure()`` in
    ``nav2_map_server/src/map_server/map_server.cpp`` and ``introspection_mode``
    from the shared ``nav2::setIntrospectionMode`` helper; see
    ``MAP_SERVER_SOURCE_DEFAULTS``.
    """
    matches = [
        p for p in parsed_params
        if p.node == "map_server"
        and not p.plugin
        and p.param == param
    ]
    assert matches, f"map_server param '{param}' is missing from the schema"
    actual = matches[0].default
    if isinstance(expected_default, bool):
        assert actual is expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    elif isinstance(expected_default, float):
        assert isinstance(actual, (int, float)) and not isinstance(actual, bool), (
            f"'{param}' default {actual!r} is not numeric (source declares a double)"
        )
        assert abs(actual - expected_default) < 1e-9, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )
    else:
        assert actual == expected_default, (
            f"'{param}' default is {actual!r}; source declares {expected_default!r}"
        )


def test_map_server_param_set_matches_source(parsed_params):
    """The map_server's own params must be exactly the source set.

    Companion to ``test_map_server_default_matches_source``: the defaults test
    pins each *present* value but would stay green if an own param were dropped
    (lost coverage) or an extra one hallucinated (a key that never binds on a
    running node). This asserts set equality against ``MAP_SERVER_SOURCE_DEFAULTS``
    over the node's own params, mirroring ``test_map_saver_param_set_matches_source``.
    map_server declares no plugins and no required user-supplied lists, so every
    one of its parameters is covered by the table.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == "map_server"
        and not p.plugin
    }
    expected = set(MAP_SERVER_SOURCE_DEFAULTS)
    assert schema_params == expected, (
        f"map_server schema params differ from source: "
        f"missing={expected - schema_params}, unexpected={schema_params - expected}"
    )


# Both costmap-filter-info servers are instances of nav2_map_server's
# CostmapFilterInfoServer (nav2_map_server/src/costmap_filter_info/
# costmap_filter_info_server.cpp, ROS 2 Jazzy). Its ``on_configure`` declares
# exactly five parameters via ``declare_or_get_parameter`` — ``filter_info_topic``,
# ``type``, ``mask_topic``, ``base`` and ``multiplier`` — and nothing else. Unlike
# the other source-pinned nodes, the *defaults* are deliberately NOT pinned here:
# the schema carries the keepout-/speed-specific sample-config values (e.g. ``type``
# 0 for keepout vs 1 for speed, and the per-filter topic names) rather than the raw
# declare_or_get defaults, so a default-equality test would not apply. What is
# source-invariant is the *parameter set*, so this pins that each node's curated
# schema params are exactly those five declared names. Update only alongside a
# verified upstream change, citing the source line.
COSTMAP_FILTER_INFO_SERVER_SOURCE_PARAMS = {
    "filter_info_topic",
    "type",
    "mask_topic",
    "base",
    "multiplier",
}


@pytest.mark.parametrize(
    "node",
    [
        pytest.param("keepout_costmap_filter_info_server", id="keepout"),
        pytest.param("speed_costmap_filter_info_server", id="speed"),
    ],
)
def test_costmap_filter_info_server_param_set_matches_source(parsed_params, node):
    """Each costmap-filter-info server's params must be exactly the source set.

    Both ``keepout_costmap_filter_info_server`` and
    ``speed_costmap_filter_info_server`` are instances of nav2_map_server's
    ``CostmapFilterInfoServer``, whose ``on_configure`` declares exactly five
    parameters (``filter_info_topic``, ``type``, ``mask_topic``, ``base``,
    ``multiplier``) in ``costmap_filter_info_server.cpp``. The generic structural
    tests never check that a node's param *set* matches what the source declares,
    so a dropped entry (lost coverage) or a hallucinated one (a key that never
    binds on a running node) would pass unnoticed — exactly what the other
    ``*_param_set_matches_source`` tests guard for their nodes. This asserts set
    equality against ``COSTMAP_FILTER_INFO_SERVER_SOURCE_PARAMS`` for each node.
    Defaults are deliberately not pinned: the schema carries the keepout-/speed-
    specific sample-config values, not the raw declare_or_get defaults.
    """
    schema_params = {
        p.param for p in parsed_params
        if p.node == node and not p.plugin
    }
    assert schema_params == COSTMAP_FILTER_INFO_SERVER_SOURCE_PARAMS, (
        f"{node} schema params differ from source: "
        f"missing={COSTMAP_FILTER_INFO_SERVER_SOURCE_PARAMS - schema_params}, "
        f"unexpected={schema_params - COSTMAP_FILTER_INFO_SERVER_SOURCE_PARAMS}"
    )


# ---------------------------------------------------------------------------
# Category taxonomy consistency
# ---------------------------------------------------------------------------


# Near-duplicate category spellings that fragment the GUI grouping: the param
# panel builds one collapsible section per distinct ``category`` string
# (param_panel.py groups by ``definition.category``), so a singular/plural or
# noun/gerund split of the same concept renders as two separate sections. Map
# each known alias to its canonical form and forbid the alias from reappearing.
CATEGORY_ALIASES = {
    "sensors": "sensor",
    "filtering": "filter",
    "debugging": "debug",
}


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_category_is_non_empty_string(entry: dict):
    """Every param must carry a non-empty string ``category``.

    ``param_panel`` groups rows by ``definition.category`` (param_panel.py builds
    one ``_CategorySection`` per distinct value) and the section header renders it
    via ``category.replace("_", " ").title()``. A ``None`` category would raise
    ``AttributeError`` on that ``.replace`` call, and an empty string would produce
    a blank, unlabelled section. ``Nav2ParamDef`` also declares ``category: str``,
    so the raw JSON must honour that contract rather than relying on the
    ``data.get("category", "general")`` fallback in ``load_schema``.
    """
    category = entry.get("category")
    assert isinstance(category, str) and category.strip(), (
        f"Param '{entry['param']}' must have a non-empty string category, "
        f"got {category!r}"
    )


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_category_uses_canonical_spelling(entry: dict):
    """Categories must use the canonical spelling, not a known duplicate alias.

    Two spellings of the same concept (e.g. 'sensor' and 'sensors') split the
    parameter panel into two sections for what is logically one group.
    """
    category = entry.get("category")
    assert category not in CATEGORY_ALIASES, (
        f"Param '{entry['param']}' uses non-canonical category '{category}'; "
        f"use '{CATEGORY_ALIASES.get(category)}' instead"
    )


# Canonical category form: lowercase, words joined by single underscores
# (e.g. ``critic_weights``, ``goal_tolerance``). Every one of the schema's
# existing categories already matches this.
_CATEGORY_FORMAT = re.compile(r"[a-z0-9]+(?:_[a-z0-9]+)*")


@pytest.mark.parametrize("entry", [pytest.param(e, id=f"{e.get('node','?')}.{e.get('param','?')}") for e in json.loads(SCHEMA_PATH.read_text())])
def test_category_is_canonical_format(entry: dict):
    """A ``category`` must be lowercase ``snake_case`` (no spaces, no capitals).

    ``param_panel`` groups rows by the *raw* ``definition.category`` string
    (param_panel.py: ``categories.setdefault(pv.definition.category, [])``) but
    the section header is rendered through ``category.replace("_", " ").title()``
    (``_CategorySection._update_header``). So two categories that differ only in
    case or in whitespace-vs-underscore — e.g. ``"Safety"`` vs ``"safety"``, or
    ``"critic weights"`` vs ``"critic_weights"`` — form two *separate*
    collapsible sections yet collapse to the *same* visible header
    (``"Safety"``, ``"Critic Weights"``), so the panel shows what looks like one
    group duplicated. ``test_category_uses_canonical_spelling`` only guards a
    hand-listed set of singular/plural aliases; this guards the textual form
    itself so a stray capital or space can never silently fragment a group.
    """
    category = entry.get("category")
    if not isinstance(category, str):
        return  # non-string categories are caught by test_category_is_non_empty_string
    assert _CATEGORY_FORMAT.fullmatch(category), (
        f"Param '{entry['param']}' category {category!r} is not canonical "
        f"lowercase snake_case; use e.g. 'critic_weights' (a stray capital or "
        f"space fragments the param panel's grouping vs an otherwise-identical "
        f"category)"
    )


# ---------------------------------------------------------------------------
# Plugins JSON structure
# ---------------------------------------------------------------------------


def test_plugins_json_top_level_keys(raw_plugins):
    expected_keys = {"planners", "controllers", "costmap_layers", "recovery_behaviors", "smoothers"}
    assert set(raw_plugins.keys()) == expected_keys, (
        f"plugins.json top-level keys mismatch. Got: {set(raw_plugins.keys())}"
    )


def test_plugins_planner_count(raw_plugins):
    assert len(raw_plugins["planners"]) >= 4, "Expected at least 4 global planners"


def test_plugins_controller_count(raw_plugins):
    assert len(raw_plugins["controllers"]) >= 3, "Expected at least 3 controllers"


def test_plugins_layer_count(raw_plugins):
    assert len(raw_plugins["costmap_layers"]) >= 4, "Expected at least 4 costmap layers"


@pytest.mark.parametrize("category", ["planners", "controllers", "costmap_layers", "recovery_behaviors", "smoothers"])
def test_plugin_entries_have_required_fields(raw_plugins, category):
    required = {"name", "plugin_class", "category", "description", "when_to_use"}
    for plugin in raw_plugins[category]:
        missing = required - plugin.keys()
        assert not missing, (
            f"Plugin '{plugin.get('name', '?')}' in {category} missing fields: {missing}"
        )


def test_plugin_classes_are_non_empty(raw_plugins):
    for category, plugins in raw_plugins.items():
        for plugin in plugins:
            assert plugin["plugin_class"].strip(), (
                f"Plugin '{plugin.get('name')}' has empty plugin_class"
            )


def test_plugin_advertised_params_exist_in_schema(raw_plugins, raw_params):
    """Every param a plugin advertises in its ``params`` list must exist in the schema.

    Each plugin entry in ``plugins.json`` carries a curated ``params`` list — the
    parameters that plugin exposes (e.g. NavFn advertises ``GridBased.tolerance``,
    ``GridBased.use_astar`` …). Those strings are hand-maintained in a *separate*
    file from ``nav2_params.json``, so nothing but this test keeps the two in sync:
    if a schema param is later renamed (e.g. the ``param``/``ros2_name`` leaf
    changes) or dropped, the plugin's advertised reference silently dangles and
    points at a parameter the schema no longer defines. The structural
    ``test_plugin_entries_have_required_fields`` only checks each plugin's own
    descriptive fields, never that these cross-references resolve. Match against the
    union of every entry's display ``param`` and its effective ``ros2_name`` (the
    live-binding key, ``ros2_name or param``) so a reference stated in either form
    is accepted; a reference matching neither is a stale pointer and fails here.
    """
    known = set()
    for entry in raw_params:
        known.add(entry["param"])
        ros2_name = entry.get("ros2_name")
        known.add(ros2_name if ros2_name else entry["param"])

    dangling = []
    for category, plugins in raw_plugins.items():
        for plugin in plugins:
            for advertised in plugin.get("params", []):
                if advertised not in known:
                    dangling.append(
                        f"{category}/{plugin.get('name', '?')} -> {advertised!r}"
                    )
    assert not dangling, (
        "plugins.json advertises param(s) with no matching entry in "
        "nav2_params.json (renamed or removed from the schema): "
        + "; ".join(dangling)
    )
