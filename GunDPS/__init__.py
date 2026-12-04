from __future__ import annotations

from typing import Any, NamedTuple

from mods_base import build_mod, hook, get_pc, BoolOption, SliderOption
import time

import unrealsdk
from unrealsdk.hooks import Type
from unrealsdk.unreal import UObject, WrappedStruct, BoundFunction


# --- Options ---

assume_vanilla_bpds = BoolOption(
    "Assume Vanilla BPDs",
    False,
    description="Correct known vanilla weapon behaviours (Vladof launcher free shots, Torgue AR grenades) and remove their (!) warning.",
)

assume_optimal_element = BoolOption(
    "Assume Optimal Element Target",
    False,
    description="Show incendiary guns as if hitting flesh and corrosive guns as if hitting armor, with the elemental bonus applied.",
)

assume_new_game_plus = BoolOption(
    "Assume New Game+",
    True,
    description="Element bonus for 'Assume Optimal Element Target'. On: 1.75x (True/Ultimate Vault Hunter). Off: 1.5x (Normal).",
)

show_extra_details = BoolOption(
    "Show Extra Details",
    True,
    description="Add notes in brackets after the DPS (hip fire, element, crit, extra shots, splash...). Off gives a plain 'DPS: x,xxx'.",
)

show_splash_info = BoolOption(
    "Show Splash Info",
    True,
    description="Show splash damage as a percentage of card damage in the extra details. It is on top of the listed damage.",
)

show_warning_marker = BoolOption(
    "Show Warning Marker (!)",
    True,
    description="Mark weapons with unusual behaviours the mod may not fully account for with (!). Shown even without extra details.",
)

show_crit_dpp = BoolOption(
    "Show Crit Damage Per Press",
    False,
    description="Add a 'Crit DPP' line: damage of one trigger pull if every shot crits. For single-shot weapons and aimed bursts.",
)

show_damage_per_throw = BoolOption(
    "Show Damage Per Throw",
    False,
    description="Tediore guns: add a 'DPT' line, the explosion damage of firing one shot and then reloading (throwing) the gun.",
)

show_part_quality = BoolOption(
    "Show Part Quality",
    False,
    description="Add a 'Quality' line scoring the gun's parts (accessory, rarity, barrel, grip, sight, stock) to help when farming copies.",
)

show_dps_on_card = BoolOption(
    "Show DPS On Item Card",
    True,
    description="Add the DPS lines to the bonus text on weapon item cards.",
)

show_dps_comparison = BoolOption(
    "Show DPS Comparison",
    True,
    description="When comparing weapons, show the DPS difference on the item card: green (+) if higher, red (-) if lower.",
)

show_dps_popup = BoolOption(
    "Show DPS Popup",
    True,
    description="Also show the DPS as a temporary popup when viewing a weapon.",
)

include_barrel_spin_up = BoolOption(
    "Include Barrel Spin-Up",
    True,
    description="Spinning barrels (e.g. Vladof) start slow. On: DPS includes the slow start, assuming the trigger is held all magazine.",
)

include_extra_shots = BoolOption(
    "Include Extra Shots",
    True,
    description="Some weapons may fire an extra bullet with a shot, using extra ammo. On: DPS includes the average effect.",
)

tediore_throw_early = BoolOption(
    "Throw Tediore Guns After First Shot",
    False,
    description="Tediore explosions grow with ammo left. On: DPS assumes you fire one shot, then reload, instead of emptying the magazine.",
)

include_tediore_reload = BoolOption(
    "Include Tediore Reload Explosion",
    True,
    description="Tediore guns explode when thrown on reload. On: DPS includes the explosion of an empty-magazine reload hitting the head.",
)

show_aimed_bursts = BoolOption(
    "Show Aimed Burst DPS",
    True,
    description="Dahl guns burst-fire while aiming. On: main DPS is the aimed burst DPS, with hip fire in brackets. Pauses are estimated.",
)

limit_jakobs_fire_rate = BoolOption(
    "Limit Semi-Automatic Fire Rate",
    True,
    description="Semi-automatic guns can't reach their listed fire rate. On: DPS uses your Clicks Per Second if it is lower.",
)

jakobs_clicks_per_second = SliderOption(
    "Clicks Per Second",
    7,
    min_value=1,
    max_value=15,
    description="Estimated trigger pulls per second for semi-automatic weapons.",
)

debug_short_dump = BoolOption(
    "Short Debug Dump",
    True,
    description="With Debug Logging on, log only key values for each weapon, not the very long full dump. Off gives the full dump.",
)

debug_logging = BoolOption(
    "Debug Logging",
    False,
    description="Write weapon diagnostics to the console log when a weapon card is shown. Leave off for normal use.",
)

display_duration = SliderOption(
    "Display Duration",
    3,
    min_value=1,
    max_value=10,
    description="How long the DPS popup stays on screen (seconds).",
)


# --- Attribute Reading ---

# Maps friendly stat names to AttributeDefinition object paths.
# Resolved at runtime via unrealsdk.find_object("AttributeDefinition", path).
WEAPON_ATTRIBUTES: dict[str, str] = {
    # Core stats used by the default DPS formula
    "damage": "D_Attributes.Weapon.WeaponDamage",
    "fire_interval": "D_Attributes.Weapon.WeaponFireInterval",
    "mag_size": "D_Attributes.Weapon.WeaponClipSize",
    "reload_time": "D_Attributes.Weapon.WeaponReloadSpeed",
    "projectiles": "D_Attributes.Weapon.WeaponProjectilesPerShot",
    "shot_cost": "D_Attributes.Weapon.WeaponShotCost",
    # Additional stats available for custom formulas
    "spread": "D_Attributes.Weapon.WeaponSpread",
    "melee_damage": "D_Attributes.Weapon.WeaponMeleeDamage",
    "status_effect_damage": "D_Attributes.Weapon.WeaponStatusEffectDamage",
    "status_effect_chance": "D_Attributes.Weapon.WeaponBaseStatusEffectChanceModifier",
    "burst_count": "D_Attributes.Weapon.WeaponAutomaticBurstCount",
    "burst_interval": "D_Attributes.Weapon.WeaponBurstInterval",
    "extra_shot_chance": "D_Attributes.Weapon.WeaponExtraShotChance",
    "projectile_speed": "D_Attributes.Weapon.WeaponProjectileSpeedMultiplier",
    "ricochets": "D_Attributes.Weapon.WeaponAdditionalRicochets",
    "equip_time": "D_Attributes.Weapon.WeaponEquipTime",
    "zoom_fov": "D_Attributes.Weapon.WeaponZoomEndFOV",
    "knockback": "D_Attributes.Weapon.WeaponKnockback",
}

_attr_cache: dict[str, UObject | None] = {}


def _find_attr(key: str) -> UObject | None:
    if key not in _attr_cache:
        try:
            _attr_cache[key] = unrealsdk.find_object("AttributeDefinition", WEAPON_ATTRIBUTES[key])
        except Exception:
            _attr_cache[key] = None
    return _attr_cache[key]


def read_weapon_stat(weapon: UObject, key: str, default: float = 0.0) -> float:
    """Read a resolved attribute value from a weapon.

    Args:
        weapon:  The WillowWeapon UObject.
        key:     A key from WEAPON_ATTRIBUTES (e.g. "damage", "fire_interval").
        default: Returned when the attribute cannot be found or read.
    """
    attr = _find_attr(key)
    if attr is None:
        return default
    try:
        val = attr.GetValue(weapon)
        return float(val[0]) if isinstance(val, (tuple, list)) else float(val)
    except Exception:
        return default


# --- Crit Calculation ---

_CRIT_ATTR_PATH = "D_Attributes.GameplayAttributes.PlayerCriticalHitBonus"

# All weapon part slot names on DefinitionData.
_PART_SLOTS = (
    "WeaponTypeDefinition",
    "BalanceDefinition",
    "ManufacturerDefinition",
    "BodyPartDefinition",
    "GripPartDefinition",
    "BarrelPartDefinition",
    "SightPartDefinition",
    "StockPartDefinition",
    "ElementalPartDefinition",
    "Accessory1PartDefinition",
    "Accessory2PartDefinition",
    "MaterialPartDefinition",
)


def _enum_name(value) -> str:
    """Name of a game enum member, e.g. "MT_PreAdd".

    str() of these enums is only the number (e.g. "1"), so the name has to
    come from .name or repr().
    """
    name = getattr(value, "name", None)
    if name:
        return str(name)
    return repr(value)


def _get_weapon_crit_parts(weapon: UObject) -> tuple[float, float, float, float]:
    """Collect crit modifiers from all weapon parts' ExternalAttributeEffects.

    Uses the bl2.parts attribute formula which separates bonuses by modifier
    type and by sign for Scale modifiers:
        Final = (Base + PreAdd) * (1 + PosScale) / (1 - NegScale) + PostAdd

    Returns (crit_preadd, crit_pos_scale, crit_neg_scale, crit_postadd).
    crit_neg_scale will be <= 0 (already negative).
    """
    crit_preadd = 0.0
    crit_pos_scale = 0.0
    crit_neg_scale = 0.0
    crit_postadd = 0.0
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return crit_preadd, crit_pos_scale, crit_neg_scale, crit_postadd

    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
        except Exception:
            continue
        if part is None:
            continue
        try:
            effects = part.ExternalAttributeEffects
        except Exception:
            continue
        if effects is None:
            continue
        for effect in effects:
            try:
                attr = effect.AttributeToModify
                if attr is None:
                    continue
                if attr.PathName(attr) != _CRIT_ATTR_PATH:
                    continue
                modifier = effect.BaseModifierValue
                bonus_value = modifier.BaseValueConstant * modifier.BaseValueScaleConstant
                modifier_type = _enum_name(effect.ModifierType)
                if "PreAdd" in modifier_type:
                    crit_preadd += bonus_value
                elif "PostAdd" in modifier_type:
                    crit_postadd += bonus_value
                else:
                    # Scale (default) - positive and negative values go in
                    # different buckets per the bl2.parts formula.
                    if bonus_value >= 0:
                        crit_pos_scale += bonus_value
                    else:
                        crit_neg_scale += bonus_value  # already negative
            except Exception:
                continue
    return crit_preadd, crit_pos_scale, crit_neg_scale, crit_postadd


# --- BPD Scanning ---
#
# BehaviorProviderDefinitions (BPDs) contain behavior trees that can change
# how a weapon fires, consumes ammo, or deals damage. We scan them for two
# purposes:
#   1. Detect unknown DPS-affecting behaviors -> show (!) warning
#   2. Read splash damage scale from Behavior_Explode instances

# Behaviors in this set are cosmetic / visual and don't affect DPS.
_HARMLESS_BEHAVIORS: set[str] = {
    "Behavior_RunBehaviorCollection",
    "Behavior_CompareFloat",
    "Behavior_SetFloatParam",
    "Behavior_SetVectorParam",
    "Behavior_SetObjectParam",
    "Behavior_AddInstanceData",
    "Behavior_ChangeSpin",
    "Behavior_Explode",  # splash damage - read separately by _get_bpd_splash_scale
    "ProjectileBehavior_Detonate",
}


def _get_bpd_behavior_names(bpd: UObject) -> list[str]:
    """Return class names of all behaviors inside a BPD.

    Used by both the DPS-behavior detector and the splash scale reader.
    """
    names: list[str] = []
    try:
        sequences = bpd.BehaviorSequences
        if sequences is None:
            return names
        for seq in sequences:
            try:
                actions = seq.BehaviorData2
                if actions is None:
                    continue
                for action in actions:
                    try:
                        behavior = action.Behavior
                        if behavior is not None:
                            names.append(str(behavior.Class.Name))
                    except Exception:
                        continue
            except Exception:
                continue
    except Exception:
        pass
    return names


def _get_bpd_splash_scale(bpd: UObject) -> float:
    """Read splash damage scale from Behavior_Explode instances in a BPD.

    Each Behavior_Explode has a DamageFormula with BaseValueScaleConstant
    representing the fraction of card damage dealt as additional splash
    (e.g. 0.8 = 80%, 1.0 = 100%).

    Returns the highest scale found, or 0.0 if no Behavior_Explode exists.
    """
    highest_scale = 0.0
    try:
        sequences = bpd.BehaviorSequences
        if sequences is None:
            return highest_scale
        for seq in sequences:
            try:
                actions = seq.BehaviorData2
                if actions is None:
                    continue
                for action in actions:
                    try:
                        behavior = action.Behavior
                        if behavior is None:
                            continue
                        if str(behavior.Class.Name) != "Behavior_Explode":
                            continue
                        scale = float(behavior.DamageFormula.BaseValueScaleConstant)
                        if scale > highest_scale:
                            highest_scale = scale
                    except Exception:
                        continue
            except Exception:
                continue
    except Exception:
        pass
    return highest_scale


def _collect_all_bpds(weapon: UObject) -> list[UObject]:
    """Gather every BPD reachable from a weapon (type, projectile, all parts).

    Used by both the splash scanner and the unknown-behavior detector to
    avoid duplicating the traversal logic.
    """
    bpds: list[UObject] = []
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return bpds

    # Weapon type and its projectile
    try:
        weapon_type = definition_data.WeaponTypeDefinition
        if weapon_type is not None:
            bpd = weapon_type.BehaviorProviderDefinition
            if bpd is not None:
                bpds.append(bpd)
            firing_mode = weapon_type.DefaultFiringModeDefinition
            if firing_mode is not None:
                proj_def = firing_mode.ProjectileDefinition
                if proj_def is not None:
                    proj_bpd = proj_def.BehaviorProviderDefinition
                    if proj_bpd is not None:
                        bpds.append(proj_bpd)
    except Exception:
        pass

    # All parts and their custom firing mode projectiles
    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
            if part is None:
                continue
            bpd = part.BehaviorProviderDefinition
            if bpd is not None:
                bpds.append(bpd)
            try:
                cfm = part.CustomFiringModeDefinition
                if cfm is not None:
                    cproj = cfm.ProjectileDefinition
                    if cproj is not None:
                        cpbpd = cproj.BehaviorProviderDefinition
                        if cpbpd is not None:
                            bpds.append(cpbpd)
            except Exception:
                pass
        except Exception:
            continue

    return bpds


def _explode_scale_from_behaviors(behaviors) -> float:
    """Sum the splash scale of every Behavior_Explode in a behavior list.

    Only formulas based on the weapon's own damage attribute count, since
    their BaseValueScaleConstant is then a fraction of card damage
    (e.g. 0.9 = 90%). Anything else is not a card-relative value.
    """
    total = 0.0
    try:
        for behavior in behaviors:
            try:
                if behavior is None or str(behavior.Class.Name) != "Behavior_Explode":
                    continue
                formula = behavior.DamageFormula
                attr = formula.BaseValueAttribute
                if attr is None:
                    continue
                if not str(attr.PathName(attr)).endswith("Weapon.WeaponDamage"):
                    continue
                total += float(formula.BaseValueScaleConstant)
            except Exception:
                continue
    except Exception:
        pass
    return total


def _get_firing_mode_splash_scale(weapon: UObject) -> float:
    """Read splash from the weapon's active firing mode (OnAnyImpact).

    Bullet-type weapons with splash (e.g. Torgue assault rifles) keep their
    Behavior_Explode in FiringModeDefinition.OnAnyImpact rather than in a
    BPD. A part's CustomFiringModeDefinition replaces the weapon type's
    default firing mode when present.
    """
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return 0.0

    modes = []
    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
            if part is None:
                continue
            custom_mode = part.CustomFiringModeDefinition
            if custom_mode is not None:
                modes.append(custom_mode)
        except Exception:
            continue
    if not modes:
        try:
            default_mode = definition_data.WeaponTypeDefinition.DefaultFiringModeDefinition
            if default_mode is not None:
                modes.append(default_mode)
        except Exception:
            pass

    best = 0.0
    for mode in modes:
        try:
            best = max(best, _explode_scale_from_behaviors(mode.OnAnyImpact))
        except Exception:
            continue
    return best


def _get_weapon_splash_scale(weapon: UObject) -> float:
    """Return the splash damage scale for a weapon.

    Takes the larger of the BPD-based scale (projectile explosions, e.g.
    launchers) and the firing-mode scale (bullet splash, e.g. Torgue ARs).
    The larger is used rather than the sum so a single explosion that is
    visible through both routes is not counted twice.
    """
    highest_scale = _get_firing_mode_splash_scale(weapon)
    for bpd in _collect_all_bpds(weapon):
        scale = _get_bpd_splash_scale(bpd)
        if scale > highest_scale:
            highest_scale = scale
    return highest_scale


def _log(msg: str) -> None:
    try:
        unrealsdk.logging.info(msg)
    except Exception:
        print(msg)


def _path(obj: UObject | None) -> str:
    if obj is None:
        return "None"
    try:
        return str(obj.PathName(obj))
    except Exception:
        return "<unreadable>"


def _probe(label: str, getter) -> UObject | None:
    """Run getter(); log the result path or the error. Returns the value."""
    try:
        value = getter()
        _log(f"[DPS debug]   {label}: {_path(value)}")
        return value
    except Exception as e:
        _log(f"[DPS debug]   {label}: ERROR {type(e).__name__}: {e}")
        return None


_DEBUG_KEYWORDS = (
    "explo", "splash", "radius", "impact", "blast",
    "projectile", "behavior", "area", "damage",
    "custom", "onany", "spin",
    "reload", "throw", "toss", "grenade", "firetype",
    "burst", "zoomed", "firingmode",
)


_RECURSE_KEYWORDS = (
    "projectile", "explo", "impact", "behavior", "splash", "blast",
    "custom", "onany", "reload", "throw", "toss", "grenade", "firingmode",
)
# Never follow references whose names suggest cosmetic data.
_RECURSE_SKIP = ("dof", "anim", "sound", "message", "effect", "camera")
_debug_seen: set[str] = set()
_throw_graph_seen: set[str] = set()


def _dump_behaviors(label: str, obj) -> None:
    """If obj is (or has) a BPD, log its behaviors and any explode formulas."""
    bpd = None
    try:
        obj.BehaviorSequences
        bpd = obj
    except Exception:
        try:
            bpd = obj.BehaviorProviderDefinition
        except Exception:
            bpd = None
    if bpd is None:
        return
    behavior_names = _get_bpd_behavior_names(bpd)
    _log(f"[DPS debug]   BPD via {label}: {_path(bpd)} -> {behavior_names}")
    # Dump the full graph of BPDs that look like they change how the weapon
    # fires or reloads (thrown Tediore guns, burst or random-count behaviors).
    if any(
        trigger in name
        for name in behavior_names
        for trigger in ("ReloadComplete", "Burst", "Random", "SpawnProjectile", "Ammo")
    ):
        path = _path(bpd)
        if path not in _throw_graph_seen:
            _throw_graph_seen.add(path)
            _dump_throw_graph(bpd)
    try:
        for seq in bpd.BehaviorSequences:
            for action in seq.BehaviorData2:
                b = action.Behavior
                if b is None:
                    continue
                cname = str(b.Class.Name)
                if "explo" not in cname.lower():
                    continue
                try:
                    f = b.DamageFormula
                    attr, init = f.BaseValueAttribute, f.InitializationDefinition
                    _log(
                        f"[DPS debug]   {cname} const={f.BaseValueConstant}"
                        f" attr={_path(attr) if attr else None}"
                        f" init={_path(init) if init else None}"
                        f" scale={f.BaseValueScaleConstant}"
                    )
                except Exception as e:
                    _log(f"[DPS debug]   {cname} formula error {type(e).__name__}: {e}")
    except Exception as e:
        _log(f"[DPS debug]   behavior scan error {type(e).__name__}: {e}")


def _dump_behavior_values(label: str, behavior) -> None:
    """Log every readable field of a behavior, and follow any projectile."""
    names: list[str] = []
    try:
        cls = behavior.Class
        for _ in range(20):
            if cls is None:
                break
            try:
                names.extend(str(f.Name) for f in cls._fields())
            except Exception:
                pass
            try:
                cls = cls._superfield
            except Exception:
                break
    except Exception as e:
        _log(f"[DPS debug]     [{label}] field names failed: {type(e).__name__}: {e}")
        return
    for name in names:
        try:
            value = getattr(behavior, name)
        except Exception:
            continue
        text = _short(value, 600)
        if text.startswith("<bound function") or text in ("None", "0", "0.0", "''", "[]"):
            continue
        _log(f"[DPS debug]     [{label}] {name} = {text}")
        # Follow a spawned projectile to its own settings and explosion.
        try:
            if str(value.Class.Name) == "ProjectileDefinition":
                path = str(value.PathName(value))
                if path not in _debug_seen:
                    debug_dump_fields(f"{label}.{name}", value, list_all=False, depth=1)
                    try:
                        _log(
                            f"[DPS debug]     {path} ProjectileBaseValues ="
                            f" {_short(value.ProjectileBaseValues, 3000)}"
                        )
                    except Exception:
                        pass
                    _dump_behaviors(f"{label}.{name}", value)
        except Exception:
            pass


def _dump_throw_graph(bpd) -> None:
    """Dump the whole behavior graph of a reload-throw (Tediore) BPD."""
    _log("[DPS debug] ----- behavior graph -----")
    try:
        for seq_index, seq in enumerate(bpd.BehaviorSequences):
            events = []
            try:
                events = [str(e.UserData.EventName) for e in seq.EventData2]
            except Exception:
                pass
            _log(f"[DPS debug]   sequence {seq_index}: events={events}")
            for action_index, action in enumerate(seq.BehaviorData2):
                behavior = action.Behavior
                if behavior is None:
                    continue
                label = f"{seq_index}.{action_index}"
                _log(
                    f"[DPS debug]   [{label}] {behavior.Class.Name}"
                    f" action={_short(action, 700)}"
                )
                _dump_behavior_values(label, behavior)
    except Exception as e:
        _log(f"[DPS debug]   throw graph failed: {type(e).__name__}: {e}")
    _log("[DPS debug] ----- end behavior graph -----")


def _debug_follow(label: str, value, depth: int) -> None:
    """Dump objects referenced by a field (single objects or arrays of them)."""
    if value is None:
        return
    items = [value]
    try:
        if not isinstance(value, str) and hasattr(value, "__len__"):
            items = list(value)[:5]
    except Exception:
        items = [value]
    for i, item in enumerate(items):
        if item is None:
            continue
        try:
            path = str(item.PathName(item))
            if str(item.Class.Name) in ("ScriptStruct", "Class"):
                continue  # struct / class definitions are just noise
        except Exception:
            continue  # a struct or plain value, not an object
        if path in _debug_seen:
            continue
        sub = label if len(items) == 1 else f"{label}[{i}]"
        debug_dump_fields(sub, item, list_all=False, depth=depth)
        _dump_behaviors(sub, item)


def _short(value, limit: int = 300) -> str:
    """Short printable form of any value: object path, or truncated repr."""
    if value is None:
        return "None"
    try:
        return str(value.PathName(value))
    except Exception:
        pass
    try:
        text = repr(value)
    except Exception:
        text = "<unrepresentable>"
    return text if len(text) <= limit else text[:limit] + "..."


def debug_dump_fields(label: str, obj, list_all: bool = True, depth: int = 0) -> None:
    """Log an object's field names and the values of damage-related fields."""
    if obj is None:
        _log(f"[DPS debug] FIELDS {label}: None")
        return
    try:
        _debug_seen.add(_path(obj))
        names: list[str] = []
        cls = obj.Class
        for _ in range(20):
            if cls is None:
                break
            try:
                names.extend(str(f.Name) for f in cls._fields())
            except Exception as e:
                _log(f"[DPS debug]   _fields error {type(e).__name__}: {e}")
            try:
                cls = cls._superfield
            except Exception:
                break
        _log(
            f"[DPS debug] FIELDS {label} ({_path(obj)}), class"
            f" {obj.Class.Name}: {len(names)} fields"
        )
        if list_all:
            _log("[DPS debug]   names: " + ", ".join(names))
        for name in names:
            lowered = name.lower()
            if not any(k in lowered for k in _DEBUG_KEYWORDS):
                continue
            try:
                value = getattr(obj, name)
                text = _short(value)
                if text.startswith("<bound function"):
                    continue
                _log(f"[DPS debug]   {name} = {text}")
            except Exception as e:
                _log(f"[DPS debug]   {name} = ERROR {type(e).__name__}: {e}")
                continue
            if (
                depth < 2
                and any(k in lowered for k in _RECURSE_KEYWORDS)
                and not any(k in lowered for k in _RECURSE_SKIP)
            ):
                _debug_follow(f"{label}.{name}", value, depth + 1)
    except Exception as e:
        _log(f"[DPS debug] FIELDS {label} failed: {type(e).__name__}: {e}")


def _log_zoom_effects(label: str, obj) -> None:
    """Log attribute modifiers that apply only while the weapon is zoomed."""
    for field in ("ZoomWeaponAttributeEffects", "ZoomExternalAttributeEffects"):
        try:
            effects = getattr(obj, field)
        except Exception:
            continue
        if not effects:
            continue
        for effect in effects:
            try:
                attr = effect.AttributeToModify
                modifier = effect.BaseModifierValue
                base_attr = modifier.BaseValueAttribute
                init = modifier.InitializationDefinition
                _log(
                    f"[DPS debug]   {label} {field}: {_path(attr)}"
                    f" {_enum_name(effect.ModifierType)}"
                    f" const={modifier.BaseValueConstant}"
                    f" attr={_path(base_attr) if base_attr else None}"
                    f" init={_path(init) if init else None}"
                    f" scale={modifier.BaseValueScaleConstant}"
                )
            except Exception as e:
                _log(
                    f"[DPS debug]   {label} {field}: unreadable effect"
                    f" ({type(e).__name__}: {e}): {_short(effect, 400)}"
                )


def debug_dump_weapon(weapon: UObject, stats: dict[str, float | bool]) -> None:
    """Log everything the splash scanner can see for this weapon."""
    try:
        _log(f"[DPS debug] ===== weapon ===== {_path(weapon)}")
        _debug_seen.clear()
        _throw_graph_seen.clear()
        _log(
            "[DPS debug] stats: "
            + ", ".join(
                f"{k}={stats.get(k)}"
                for k in (
                    "damage", "projectiles", "fire_rate", "mag_size",
                    "reload_time", "shot_cost", "crit_mult",
                    "splash_scale", "pure_splash", "has_bpd",
                    "throw_damage", "extra_shot_chance", "spin_up_duration", "spin_up_start_mult",
                    "reload_explosion_damage",
                    "fire_interval", "burst_count", "burst_interval",
                    "aimed_burst_count", "aimed_rate",
                )
            )
        )

        # Where do BPDs come from?
        definition_data = _probe("DefinitionData", lambda: weapon.DefinitionData)
        wtype = _probe(
            "WeaponTypeDefinition",
            lambda: weapon.DefinitionData.WeaponTypeDefinition,
        )
        if wtype is not None:
            _probe("type.BehaviorProviderDefinition", lambda: wtype.BehaviorProviderDefinition)
            fmode = _probe("type.DefaultFiringModeDefinition", lambda: wtype.DefaultFiringModeDefinition)
            if fmode is not None:
                proj = _probe("firing_mode.ProjectileDefinition", lambda: fmode.ProjectileDefinition)
                if proj is not None:
                    _probe("projectile.BehaviorProviderDefinition", lambda: proj.BehaviorProviderDefinition)
        if definition_data is not None:
            for slot in _PART_SLOTS:
                try:
                    part = getattr(definition_data, slot)
                except Exception:
                    continue
                if part is None:
                    continue
                bpd_path = "ERROR"
                try:
                    bpd_path = _path(part.BehaviorProviderDefinition)
                except Exception as e:
                    bpd_path = f"ERROR {type(e).__name__}: {e}"
                _log(f"[DPS debug]   {slot}: {_path(part)} | BPD: {bpd_path}")

        # What is inside each BPD the scanner actually visits?
        bpds = _collect_all_bpds(weapon)
        _log(f"[DPS debug] scanner visits {len(bpds)} BPD(s)")
        for bpd in bpds:
            names = _get_bpd_behavior_names(bpd)
            _log(f"[DPS debug] BPD {_path(bpd)}: {names}")
            try:
                for seq in bpd.BehaviorSequences:
                    for action in seq.BehaviorData2:
                        b = action.Behavior
                        if b is None or str(b.Class.Name) != "Behavior_Explode":
                            continue
                        f = b.DamageFormula
                        attr = f.BaseValueAttribute
                        init = f.InitializationDefinition
                        _log(
                            f"[DPS debug]   EXPLODE const={f.BaseValueConstant}"
                            f" attr={_path(attr) if attr else None}"
                            f" init={_path(init) if init else None}"
                            f" scale={f.BaseValueScaleConstant}"
                        )
            except Exception as e:
                _log(f"[DPS debug]   explode scan error {type(e).__name__}: {e}")

        _log(
            "[DPS debug] firing-mode splash scale ="
            f" {_get_firing_mode_splash_scale(weapon)}, BPD splash scale ="
            f" {max([_get_bpd_splash_scale(b) for b in _collect_all_bpds(weapon)] or [0.0])}"
        )

        # Attribute modifiers that apply only while zoomed (e.g. Dahl bursts).
        _log("[DPS debug] zoom attribute effects:")
        if wtype is not None:
            _log_zoom_effects("weapon type", wtype)
        for slot in _PART_SLOTS:
            try:
                part = getattr(definition_data, slot)
            except Exception:
                continue
            if part is not None:
                _log_zoom_effects(slot, part)
        try:
            _log(
                "[DPS debug]   weapon ZoomWeaponAttributeModifiers ="
                f" {_short(weapon.ZoomWeaponAttributeModifiers, 1200)}"
            )
        except Exception:
            pass

        # Crit modifiers on the weapon's parts.
        _log("[DPS debug] crit effects (part, modifier type, constant, scale):")
        for slot in _PART_SLOTS:
            try:
                part = getattr(definition_data, slot)
                if part is None:
                    continue
                effects = part.ExternalAttributeEffects
            except Exception:
                continue
            if effects is None:
                continue
            for effect in effects:
                try:
                    attr = effect.AttributeToModify
                    if attr is None or attr.PathName(attr) != _CRIT_ATTR_PATH:
                        continue
                    modifier = effect.BaseModifierValue
                    _log(
                        f"[DPS debug]   {slot} ({_path(part)}):"
                        f" {_enum_name(effect.ModifierType)}"
                        f" const={modifier.BaseValueConstant}"
                        f" scale={modifier.BaseValueScaleConstant}"
                    )
                except Exception as e:
                    _log(f"[DPS debug]   {slot}: crit effect error {type(e).__name__}: {e}")

        # Barrel spin-up (Vladof minigun-style barrels) settings.
        _log("[DPS debug] spin-up settings:")
        for slot in _PART_SLOTS:
            try:
                part = getattr(definition_data, slot)
            except Exception:
                continue
            if part is None:
                continue
            found = {}
            for spin_field in (
                "bIsSpinningEnabled",
                "SpinUpDuration",
                "SpinDownDuration",
                "StartingSpinUpFireIntervalMultiplier",
            ):
                try:
                    found[spin_field] = getattr(part, spin_field)
                except Exception:
                    pass
            if found:
                _log(f"[DPS debug]   {slot} ({_path(part)}): {found}")
        try:
            _log(f"[DPS debug]   weapon type BarrelSpinMode = {wtype.BarrelSpinMode}")
        except Exception as e:
            _log(f"[DPS debug]   weapon type BarrelSpinMode: ERROR {type(e).__name__}: {e}")

        try:
            _log(
                "[DPS debug]   weapon type ProjectileBaseValues ="
                f" {_short(wtype.ProjectileBaseValues, 3000)}"
            )
        except Exception as e:
            _log(f"[DPS debug]   weapon type ProjectileBaseValues: ERROR {type(e).__name__}: {e}")

        # Fire-rate related fields on the weapon type (for odd fire patterns).
        for fire_field in (
            "FireRate",
            "ShortFireIntervalModPower",
            "LongFireIntervalModPower",
            "BurstInterval",
            "AutomaticBurstCount",
            "ExtraShotDelay",
        ):
            try:
                _log(f"[DPS debug]   weapon type {fire_field} = {_short(getattr(wtype, fire_field))}")
            except Exception as e:
                _log(f"[DPS debug]   weapon type {fire_field}: ERROR {type(e).__name__}: {e}")

        if not debug_short_dump.value:
            # Field dump: find where splash data actually lives.
            try:
                fm = wtype.DefaultFiringModeDefinition if wtype is not None else None
            except Exception:
                fm = None
            debug_dump_fields("default firing mode", fm)
            debug_dump_fields("weapon type", wtype)
            for slot in (
                "BarrelPartDefinition",
                "BodyPartDefinition",
                "ElementalPartDefinition",
                "BalanceDefinition",
            ):
                try:
                    part = getattr(definition_data, slot)
                except Exception:
                    part = None
                debug_dump_fields(slot, part, list_all=True)
            debug_dump_fields("weapon instance", weapon, list_all=True)
        _log("[DPS debug] ===== end weapon =====")
    except Exception as e:
        _log(f"[DPS debug] dump failed: {type(e).__name__}: {e}")


def _has_nonstandard_bpd(weapon: UObject) -> bool:
    """Return True if any weapon BPD contains unknown DPS-affecting behaviors.

    Also returns True if any part has a CustomFiringModeDefinition, since
    normal weapons never have one and it indicates special projectile
    behaviour we can't calculate without building a tool to evaluate
    without building a proper interpreter for BPDs.
    """
    for bpd in _collect_all_bpds(weapon):
        for name in _get_bpd_behavior_names(bpd):
            if name not in _HARMLESS_BEHAVIORS:
                return True

    # Custom firing modes on parts indicate special projectile behaviour
    try:
        definition_data = weapon.DefinitionData
        for slot in _PART_SLOTS:
            try:
                part = getattr(definition_data, slot)
                if part is not None and part.CustomFiringModeDefinition is not None:
                    return True
            except Exception:
                continue
    except Exception:
        pass

    return False


# --- Pure Splash Detection ---


def _get_effective_firing_mode(weapon: UObject):
    """The firing mode the weapon actually uses.

    A part's CustomFiringModeDefinition (e.g. a barrel that fires homing
    projectiles) replaces the weapon type's default firing mode.
    """
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return None
    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
            if part is None:
                continue
            custom_mode = part.CustomFiringModeDefinition
            if custom_mode is not None:
                return custom_mode
        except Exception:
            continue
    try:
        return definition_data.WeaponTypeDefinition.DefaultFiringModeDefinition
    except Exception:
        return None


def _is_pure_splash(weapon: UObject) -> bool:
    """Return True if the weapon delivers ALL its card damage as splash.

    Rocket-type firing modes (FireType == EWWFT_Rocket) deal all damage
    through an explosion, which cannot crit. This is checked on the firing
    mode the weapon actually uses, so a barrel that swaps bullets for rockets
    (e.g. a homing-dart barrel) is recognised. Bullet/hitscan weapons deliver
    card damage as a direct hit (crittable) even if they also have splash.
    """
    try:
        firing_mode = _get_effective_firing_mode(weapon)
        if firing_mode is not None:
            fire_type = str(firing_mode.FireType)
            # EWWFT_Rocket == 2 (str() of the enum is just its number)
            if "Rocket" in fire_type or fire_type == "2":
                return True
        # Fallback: weapon type name
        weapon_type = weapon.DefinitionData.WeaponTypeDefinition
        type_name = str(weapon_type.Name) if weapon_type.Name is not None else ""
        if "Launcher" in type_name:
            return True
    except Exception:
        pass
    return False


# --- Vanilla BPD Assumptions ---
#
# These corrections assume unmodded weapon archetypes. Only applied when
# the "Assume Vanilla BPDs" option is enabled, since mods may change what
# these weapons do.

_VANILLA_MAG_SIZE_OVERRIDES: dict[tuple[str, str], float] = {
    ("Vladof", "Launcher"): 1.5,  # every 3rd shot is free
}

_VANILLA_SPLASH_BARRELS: tuple[str, ...] = (
    "AR_Barrel_Torgue",  # converts bullets to grenades (pure splash)
)


def _get_manufacturer_name(weapon: UObject) -> str:
    try:
        mfr = weapon.DefinitionData.ManufacturerDefinition
        if mfr is not None:
            return str(mfr.Name)
    except Exception:
        pass
    return ""


def _get_weapon_type_name(weapon: UObject) -> str:
    try:
        wtype = weapon.DefinitionData.WeaponTypeDefinition
        if wtype is not None:
            return str(wtype.Name)
    except Exception:
        pass
    return ""


def _is_vanilla_splash_barrel(weapon: UObject) -> bool:
    """Return True if the barrel is known to convert bullets to pure splash."""
    try:
        barrel = weapon.DefinitionData.BarrelPartDefinition
        if barrel is not None:
            barrel_path = str(barrel.PathName(barrel))
            for pattern in _VANILLA_SPLASH_BARRELS:
                if pattern in barrel_path:
                    return True
    except Exception:
        pass
    return False


def _get_vanilla_mag_size_mult(weapon: UObject) -> float | None:
    """Return the mag size multiplier for a known vanilla BPD combo, or None."""
    manufacturer = _get_manufacturer_name(weapon)
    type_name = _get_weapon_type_name(weapon)
    for (mfr_pattern, type_pattern), multiplier in _VANILLA_MAG_SIZE_OVERRIDES.items():
        if mfr_pattern in manufacturer and type_pattern in type_name:
            return multiplier
    return None


# --- Tediore Reload Explosion ---
#
# Tediore weapons throw themselves when reloaded, and the thrown gun explodes.
# Measured in game (hitting the head, which gave the same number every time on
# the shotguns), with the damage at 1 or 0 ammo left:
#
#     Shotgun (10 pellets)   7978 / damage 1773 = 4.500
#     Shotgun ( 6 pellets)   4739 / damage 1634 = 2.900
#     Shotgun ( 6 pellets)    988 / damage  341 = 2.897
#     Shotgun ( 6 pellets)   2626 / damage  906 = 2.898
#     Pistol                 1614 / damage 1681 = 0.960 (varies with hit spot)
#     SMG                     963 / damage  963 = 1.000 (same wherever hit)
#     Launcher             29726 / damage 29726 = 1.000 (same wherever hit)
#
# Damage is proportional to the ammo left, and an empty reload counts as one
# ammo, so an empty-magazine reload explodes for card damage times a factor.
# The ammo per shot, magazine size and gun level do not matter. For shotguns
# the factor depends on the pellet count, and fits all four measured guns to
# within 0.1%:
#
#     factor = 0.5 + 0.4 * pellets
#
# Only 6 and 10 pellets have been measured. For single-projectile guns the
# factor is 1.0 for SMGs and launchers (measured exactly, with 1 shot fired and
# empty, on 2 SMGs and 2 launchers) and 0.96 for pistols (3 pistols measured
# 0.957 to 0.967, a little varying with where the blast is hit). This is an
# empirical fit, not
# read from the game, whose data uses its own level-based table.
#
# Each entry is (weapon type text, constant, per pellet): the explosion is
# card damage * (constant + per_pellet * pellets).
_TEDIORE_RELOAD_FORMULAS: tuple[tuple[str, float, float], ...] = (
    ("Shotgun", 0.5, 0.4),
    ("Pistol", 0.0, 0.96),
    ("SMG", 0.0, 1.0),
    ("Launcher", 0.0, 1.0),
)


def _get_tediore_reload_formula(weapon: UObject) -> tuple[float, float] | None:
    """Return (constant, per_pellet) for a Tediore weapon whose reload
    explosion is known, else None."""
    if "Tediore" not in _get_manufacturer_name(weapon):
        return None
    try:
        weapon_type = weapon.DefinitionData.WeaponTypeDefinition
        path = str(weapon_type.PathName(weapon_type))
    except Exception:
        return None
    for type_text, constant, per_pellet in _TEDIORE_RELOAD_FORMULAS:
        if type_text in path:
            return constant, per_pellet
    return None


# --- Aimed Burst Fire (Dahl) ---
#
# While aiming (zoomed), weapons get extra attribute modifiers from their type
# and parts (ZoomWeaponAttributeEffects). On Dahl guns these add to the burst
# count (e.g. +1 on pistols, +2 on snipers, +3 on rifles and SMGs) and, on
# rifles and SMGs, shorten the delay between shots inside a burst. Hip fire is
# a burst count of 1 (one shot per trigger pull) or 0 (fully automatic).
#
# Dahl barrels add to the burst count through a modifier that scales the
# "weapon is Dahl" flag attribute (+2 on Dahl guns), giving 5-shot bursts.
#
# Measured in game while holding the trigger, bullets per second aimed:
#
#     Pistol   2-shot bursts   4.4 to 5.1   (model 5.3)
#     Rifle    3-shot bursts   4.7          (model 4.6)
#     Sniper   3-shot bursts   2.6          (model 2.6)
#     SMG      3-shot bursts   6.6          (model 6.4)
#     Rifle    5-shot bursts   7.5 to 7.9   (model 7.2)
#     Sniper   5-shot bursts   3.2          (model 3.2)
#     Rifle "double tap", 2-shot bursts   ~4.9 to 5.2   (model 4.2)
#     Lascaux SMG, 9-shot bursts, 10.1 cycles/s measured (model 10.1)
#
# The pause between bursts is not fully understood. This fits all four guns to
# within about 15%:
#
#     burst period = burst interval + shots * aimed shot interval
#                    - 2 * (hip shot interval - aimed shot interval)
#
# so it is only an estimate.


_path_attr_cache: dict[str, UObject | None] = {}


def _read_attribute_path(weapon: UObject, path: str) -> float | None:
    """Read any attribute's value for a weapon by its object path, or None."""
    if path not in _path_attr_cache:
        try:
            _path_attr_cache[path] = unrealsdk.find_object("AttributeDefinition", path)
        except Exception:
            _path_attr_cache[path] = None
    attr = _path_attr_cache[path]
    if attr is None:
        return None
    try:
        value = attr.GetValue(weapon)
        return float(value[0]) if isinstance(value, (tuple, list)) else float(value)
    except Exception:
        return None


def _get_zoom_modifiers(weapon: UObject, attribute_key: str) -> tuple[float, float, float]:
    """Sum the zoom-only modifiers for an attribute as (pre_add, scale, post_add)."""
    attribute_path = WEAPON_ATTRIBUTES[attribute_key]
    pre_add = scale = post_add = 0.0
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return pre_add, scale, post_add
    for slot in _PART_SLOTS:  # includes the weapon type
        try:
            holder = getattr(definition_data, slot)
            if holder is None:
                continue
            effects = holder.ZoomWeaponAttributeEffects
        except Exception:
            continue
        if not effects:
            continue
        for effect in effects:
            try:
                attr = effect.AttributeToModify
                if attr is None or attr.PathName(attr) != attribute_path:
                    continue
                modifier = effect.BaseModifierValue
                if modifier.InitializationDefinition is not None:
                    continue
                value = float(modifier.BaseValueConstant)
                # Some modifiers scale another attribute. A Dahl barrel's burst
                # bonus is the "weapon is Dahl" flag (1 on Dahl guns) times 2.
                base_attr = modifier.BaseValueAttribute
                if base_attr is not None:
                    attr_value = _read_attribute_path(weapon, str(base_attr.PathName(base_attr)))
                    if attr_value is None:
                        continue
                    value += attr_value
                value *= float(modifier.BaseValueScaleConstant)
                modifier_type = _enum_name(effect.ModifierType)
                if "PreAdd" in modifier_type:
                    pre_add += value
                elif "PostAdd" in modifier_type:
                    post_add += value
                else:
                    scale += value
            except Exception:
                continue
    return pre_add, scale, post_add


def _zoomed_value(weapon: UObject, attribute_key: str, current: float) -> float:
    """An attribute's value while zoomed, applying the zoom-only modifiers."""
    pre_add, scale, post_add = _get_zoom_modifiers(weapon, attribute_key)
    return (current + pre_add) * (1.0 + scale) + post_add


def _get_aimed_burst_rate(weapon: UObject, stats: dict[str, float | bool]) -> tuple[float, float]:
    """Return (burst_length, average_bullets_per_second) while aiming.

    Returns (0.0, 0.0) if aiming does not turn the weapon into a burst weapon.
    """
    hip_count = stats["burst_count"]
    burst_length = _zoomed_value(weapon, "burst_count", hip_count)
    if burst_length < 2.0 or burst_length <= hip_count:
        return 0.0, 0.0
    hip_interval = stats["fire_interval"]
    aimed_interval = max(_zoomed_value(weapon, "fire_interval", hip_interval), 0.005)
    burst_interval = max(_zoomed_value(weapon, "burst_interval", stats["burst_interval"]), 0.0)
    if hip_interval <= 0:
        return 0.0, 0.0
    period = (
        burst_interval
        + burst_length * aimed_interval
        - 2.0 * (hip_interval - aimed_interval)
    )
    period = max(period, burst_length * aimed_interval)
    return burst_length, burst_length / period


# --- Barrel Spin-Up ---


def _get_spin_up_settings(weapon: UObject) -> tuple[float, float]:
    """Return (spin_up_duration_seconds, starting_interval_multiplier).

    Weapons with a spinning barrel (e.g. Vladof minigun barrels) start firing
    with each shot delayed by `starting_interval_multiplier` times the normal
    delay, speeding up to the listed fire rate over `spin_up_duration`
    seconds. Returns (0.0, 1.0) for weapons without spin-up.
    """
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return 0.0, 1.0

    # The weapon type must use the "spin up to full fire rate" mode.
    try:
        mode = definition_data.WeaponTypeDefinition.BarrelSpinMode
        # str() of this enum is just its number (1), so look at repr(), which
        # includes the name (BSM_SpinUpToFullFireRate), or the number itself.
        if "SpinUpToFullFireRate" not in repr(mode) and int(mode) != 1:
            return 0.0, 1.0
    except Exception:
        pass

    start_mult = 1.0
    part_duration = 0.0
    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
            if part is None or not bool(part.bIsSpinningEnabled):
                continue
            start_mult = float(part.StartingSpinUpFireIntervalMultiplier)
            formula = part.SpinUpDuration
            part_duration = float(formula.BaseValueConstant) * float(
                formula.BaseValueScaleConstant
            )
        except Exception:
            continue
        break

    if start_mult <= 1.0:
        return 0.0, 1.0

    # Prefer the weapon's own resolved value, which includes any modifiers.
    duration = part_duration
    try:
        resolved = float(weapon.BarrelSpinUpDuration)
        if resolved > 0:
            duration = resolved
    except Exception:
        pass

    if duration <= 0:
        return 0.0, 1.0
    return duration, start_mult


def _spin_up_fire_time(
    shots: float, base_interval: float, duration: float, start_mult: float
) -> float:
    """Seconds taken to fire `shots` shots while the barrel spins up.

    Each shot's delay shrinks in a straight line from `start_mult` times the
    normal delay down to the normal delay over `duration` seconds of firing.
    Assumes the trigger is held for the whole magazine.
    """
    elapsed = 0.0
    whole_shots = int(shots)
    for _ in range(whole_shots):
        progress = min(elapsed / duration, 1.0)
        elapsed += base_interval * (start_mult - (start_mult - 1.0) * progress)
    remainder = shots - whole_shots
    if remainder > 0:
        # A fractional shot (shot cost not dividing the magazine): approximate
        # it at the current speed.
        progress = min(elapsed / duration, 1.0)
        elapsed += remainder * base_interval * (
            start_mult - (start_mult - 1.0) * progress
        )
    return elapsed


# --- Jakobs Semi-Automatic Detection ---

# Jakobs pistols, assault rifles and shotguns fire once per trigger pull.
# Matched against the weapon type's path (e.g. GD_Weap_AssaultRifle.A_Weapons...).
_JAKOBS_SEMI_AUTO_TYPES: tuple[str, ...] = ("Pistol", "AssaultRifle", "Shotgun")


def _is_jakobs_semi_auto(weapon: UObject) -> bool:
    """Return True for Jakobs weapons that fire once per trigger pull."""
    if "Jakobs" not in _get_manufacturer_name(weapon):
        return False
    try:
        weapon_type = weapon.DefinitionData.WeaponTypeDefinition
        path = str(weapon_type.PathName(weapon_type))
    except Exception:
        return False
    return any(kind in path for kind in _JAKOBS_SEMI_AUTO_TYPES)


# --- Element Detection ---


def _has_flesh_armor_element(weapon: UObject) -> bool:
    """Return True if the weapon is incendiary or corrosive.

    Checks each part's CustomDamageTypeDefinition path for the element name
    (e.g. GD_Incendiary.DamageType.DmgType_Incendiary_Impact). Incendiary is
    strong against flesh and corrosive against armor; other elements have no
    optimal-target bonus.
    """
    try:
        definition_data = weapon.DefinitionData
    except Exception:
        return False
    for slot in _PART_SLOTS:
        try:
            part = getattr(definition_data, slot)
            if part is None:
                continue
            damage_type = part.CustomDamageTypeDefinition
            if damage_type is None:
                continue
            path = str(damage_type.PathName(damage_type))
            if "Incendiary" in path or "Corrosive" in path:
                return True
        except Exception:
            continue
    return False


# --- Stat Collection ---


def get_weapon_stats(weapon: UObject) -> dict[str, float | bool]:
    """Read all weapon stats into a dict.

    Every key from WEAPON_ATTRIBUTES is included with its resolved float
    value, plus the following derived entries:

    Derived floats:
        fire_rate      - Shots per second (1 / fire_interval).
        crit_mult      - Crit multiplier from weapon parts using the
                         bl2.parts attribute formula.
        splash_scale   - Fraction of card damage dealt as additional splash
                         (e.g. 0.8 = 80%).  Read from Behavior_Explode
                         instances in the weapon's BPDs.  0.0 if none.

    Flags (bool):
        has_bpd        - True if any BPD on the weapon contains behaviors
                         not in the known-harmless set, or if any part has
                         a CustomFiringModeDefinition.  The display appends
                         "(!)" to warn the user.
        pure_splash    - True if ALL card damage is delivered as splash
                         (e.g. rocket launchers).  Splash cannot crit.
    """
    stats: dict[str, float | bool] = {
        key: read_weapon_stat(weapon, key) for key in WEAPON_ATTRIBUTES
    }

    # --- Derived floats ---

    # Weapons with shot_cost 0 never consume ammo and never reload.
    # Set reload_time to 0 and shot_cost to 1 so the DPS formula
    # naturally simplifies to: damage * projectiles * fire_rate.
    if stats["shot_cost"] <= 0:
        stats["shot_cost"] = 1.0
        stats["reload_time"] = 0.0

    fire_interval = stats["fire_interval"]
    stats["fire_rate"] = (1.0 / fire_interval) if fire_interval > 0 else 0.0

    # Tediore reload explosion when the magazine has been emptied (see above).
    stats["reload_explosion_damage"] = 0.0
    stats["reload_after_shots"] = 0.0
    stats["throw_damage"] = 0.0
    formula = _get_tediore_reload_formula(weapon)
    if formula is not None:
        constant, per_pellet = formula
        pellets = max(stats["projectiles"], 1.0)
        # Damage for one ammo's worth; an empty reload counts as one ammo.
        per_ammo = stats["damage"] * (constant + per_pellet * pellets)
        # Damage per throw: fire one shot, then reload with the rest left.
        stats["throw_damage"] = per_ammo * max(
            stats["mag_size"] - stats["shot_cost"], 1.0
        )
    if include_tediore_reload.value:
        if formula is not None:
            if tediore_throw_early.value:
                # Fire one shot, then reload with the rest of the ammo left.
                ammo_left = max(stats["mag_size"] - stats["shot_cost"], 1.0)
                stats["reload_explosion_damage"] = per_ammo * ammo_left
                stats["reload_after_shots"] = 1.0
            else:
                stats["reload_explosion_damage"] = per_ammo

    # Extra shots: each firing cycle has this chance of also firing a second
    # bullet shortly afterwards. Only a chance between 0 and 1 is used.
    extra_chance = stats["extra_shot_chance"]
    stats["extra_shots_applied"] = (
        extra_chance if include_extra_shots.value and 0.0 < extra_chance < 1.0 else 0.0
    )

    # Spinning barrels start slow and reach the listed fire rate.
    stats["spin_up_duration"] = 0.0
    stats["spin_up_start_mult"] = 1.0
    if include_barrel_spin_up.value:
        spin_duration, spin_mult = _get_spin_up_settings(weapon)
        stats["spin_up_duration"] = spin_duration
        stats["spin_up_start_mult"] = spin_mult

    # Jakobs semi-auto weapons: the listed fire rate is a ceiling, but the
    # player's trigger finger is usually the limit.
    stats["fire_rate_cap"] = 0.0
    stats["fire_rate_listed"] = stats["fire_rate"]

    # Weapons that fire one shot per trigger pull: Jakobs guns, plus anything
    # whose own burst count is 1 (e.g. Dahl pistols and snipers when not aimed).
    one_shot_per_pull = _is_jakobs_semi_auto(weapon) or stats["burst_count"] == 1.0
    if limit_jakobs_fire_rate.value and one_shot_per_pull:
        click_rate = float(jakobs_clicks_per_second.value)
        if 0 < click_rate < stats["fire_rate"]:
            stats["fire_rate"] = click_rate
            stats["fire_rate_cap"] = click_rate

    # Aimed burst fire (Dahl): average bullets per second while aiming.
    stats["aimed_burst_count"] = 0.0
    stats["aimed_rate"] = 0.0
    if show_aimed_bursts.value:
        burst_length, aimed_rate = _get_aimed_burst_rate(weapon, stats)
        stats["aimed_burst_count"] = burst_length
        stats["aimed_rate"] = aimed_rate

    # Shots fired per trigger pull, for the "Crit DPP" line: a burst while
    # aiming, or one shot for weapons that fire once per pull.
    stats["press_shots"] = 0.0
    if stats["aimed_burst_count"] >= 2.0:
        stats["press_shots"] = stats["aimed_burst_count"]
    elif one_shot_per_pull:
        stats["press_shots"] = 1.0

    # crit_neg_scale is already negative, so (1 - negative) == (1 + abs).
    crit_preadd, crit_pos_scale, crit_neg_scale, crit_postadd = _get_weapon_crit_parts(weapon)
    neg_scale_divisor = 1.0 - crit_neg_scale
    if neg_scale_divisor <= 0:
        neg_scale_divisor = 0.001
    stats["crit_mult"] = (2.0 + crit_preadd) * (
        1.0 + crit_pos_scale
    ) / neg_scale_divisor + crit_postadd

    stats["splash_scale"] = _get_weapon_splash_scale(weapon)

    # Optimal-target elemental bonus (incendiary vs flesh, corrosive vs armor).
    element_mult = 1.0
    if assume_optimal_element.value and _has_flesh_armor_element(weapon):
        element_mult = 1.75 if assume_new_game_plus.value else 1.5
    stats["element_mult"] = element_mult

    # --- Vanilla BPD corrections ---

    vanilla_corrected = False
    if assume_vanilla_bpds.value:
        vanilla_mag_mult = _get_vanilla_mag_size_mult(weapon)
        if vanilla_mag_mult is not None:
            stats["mag_size"] = float(stats["mag_size"]) * vanilla_mag_mult
            vanilla_corrected = True

    # --- Flags ---

    has_bpd = _has_nonstandard_bpd(weapon)
    if vanilla_corrected:
        has_bpd = False
    stats["has_bpd"] = has_bpd

    pure_splash = _is_pure_splash(weapon)
    if assume_vanilla_bpds.value and _is_vanilla_splash_barrel(weapon):
        pure_splash = True
    stats["pure_splash"] = pure_splash

    return stats


# --- DPS Calculation ---
#
# To use a custom formula, replace calc_dps() with your own function that
# takes a stats dict (from get_weapon_stats) and returns a tuple or None.


def calc_dps(stats: dict[str, float | bool]) -> tuple[float, float] | None:
    """Calculate weapon DPS, split into impact and splash components.

    Impact DPS is crittable. Splash DPS is not.

    Formula:
        single_shot_damage = damage * projectiles
        shots_per_mag      = mag_size / shot_cost
        base_dps = (single_shot_damage * fire_rate * shots_per_mag)
                 / (fire_rate * reload_time + shots_per_mag)

    Normal weapons (direct hit + splash on top):
        impact_dps = base_dps
        splash_dps = base_dps * splash_scale

    Pure-splash weapons (launchers, Torgue barrels): the card damage IS the
    explosion, so there is no separate impact hit and nothing is added on
    top:
        impact_dps = 0
        splash_dps = base_dps * (splash_scale, or 1.0 if none was found)

    Returns:
        (impact_dps, splash_dps) tuple, or None if stats are invalid.
    """
    fire_rate = stats["fire_rate"]
    mag_size = stats["mag_size"]
    shot_cost = stats["shot_cost"]
    reload_time = stats["reload_time"]
    damage = stats["damage"]
    projectile_count = stats["projectiles"]
    splash_scale = float(stats.get("splash_scale", 0.0))

    if fire_rate <= 0 or mag_size <= 0:
        return None

    shots_per_mag = mag_size / shot_cost
    # Tediore early throw: reload after a few shots instead of emptying the
    # magazine, so only that many shots are fired per cycle.
    shots_before_reload = float(stats.get("reload_after_shots", 0.0))
    if shots_before_reload > 0:
        shots_per_mag = min(shots_per_mag, shots_before_reload)
    single_shot_damage = damage * max(projectile_count, 1.0)

    spin_duration = float(stats.get("spin_up_duration", 0.0))
    spin_mult = float(stats.get("spin_up_start_mult", 1.0))
    extra_chance = float(stats.get("extra_shots_applied", 0.0))

    # Each firing cycle fires one bullet, plus an extra bullet some of the
    # time. Extra bullets use ammo too, so the magazine takes fewer cycles to
    # empty. Damage per magazine is unchanged: it is still one bullet per ammo.
    cycles_per_mag = shots_per_mag / (1.0 + extra_chance)

    if spin_duration > 0 and spin_mult > 1.0:
        # Spinning barrel: the early cycles are slower than the listed rate.
        fire_time = _spin_up_fire_time(
            cycles_per_mag, 1.0 / fire_rate, spin_duration, spin_mult
        )
    else:
        fire_time = cycles_per_mag / fire_rate

    cycle_time = fire_time + reload_time
    if cycle_time <= 0:
        return None
    base_dps = (single_shot_damage * shots_per_mag) / cycle_time

    # Tediore reload explosion, once per magazine cycle. It is splash damage,
    # so it is part of the splash figure and cannot crit.
    reload_dps = float(stats.get("reload_explosion_damage", 0.0)) / cycle_time

    if bool(stats.get("pure_splash", False)):
        scale = splash_scale if splash_scale > 0 else 1.0
        return 0.0, base_dps * scale + reload_dps

    return base_dps, base_dps * splash_scale + reload_dps


# --- Part Quality ---
#
# A rough "how good are this gun's parts" score for people farming copies of
# a weapon. Each point is a part that gives a real bonus (or at least no
# penalty) on that kind of weapon. Rarity counts too: purple or better for
# randomly generated guns, blue or better for unique (red text) guns.
#
#   Accessory   any accessory                                 (all weapons)
#   Rarity      see above                                     (all weapons)
#   Barrel      same manufacturer as the gun, or E-Tech       (not Tediore shotguns)
#   Grip        same manufacturer as the gun
#   Sight       Jakobs on pistols/rifles/shotguns/snipers, Hyperion on SMGs
#   Stock       Dahl SMGs and snipers: Dahl; other SMGs: not Bandit;
#               launchers: not Tediore
#
# Maximum: 6 for SMGs and Dahl snipers, 5 for other snipers, pistols, rifles,
# shotguns and launchers, 4 for Tediore shotguns (no barrel to score).

_MANUFACTURERS = (
    "bandit", "dahl", "hyperion", "jakobs", "maliwan", "tediore", "torgue", "vladof",
)


def _part_makers(part_path: str) -> set[str]:
    """Manufacturers named in a part's own name (e.g. AR_Barrel_Vladof_Minigun)."""
    name = part_path.rsplit(".", 1)[-1].lower()
    return {token for token in name.split("_") if token in _MANUFACTURERS}


def _is_unique_path(balance_path: str) -> bool:
    path = balance_path.lower()
    return "a_weapons_unique" in path or "a_weapons_legendary" in path


_BARREL_COMMON_WORDS = {
    "smg", "pistol", "ar", "sr", "sg", "l", "rl", "barrel", "alien", *_MANUFACTURERS,
}


def _has_special_barrel_name(barrel_path: str) -> bool:
    """True for barrels named after a unique gun (SMG_Barrel_Bandit_Lascaux)."""
    name = barrel_path.rsplit(".", 1)[-1].lower()
    return any(token not in _BARREL_COMMON_WORDS for token in name.split("_"))


def _rarity_point(balance_path: str) -> bool:
    """Purple or better if randomly generated, blue or better if unique."""
    path = balance_path.lower()
    name = path.rsplit(".", 1)[-1]
    if "a_weapons_legendary" in path:
        return True
    tier = 0
    for token in name.split("_"):
        if token.isdigit():
            tier = int(token)
            break
    if "veryrare" in name or "alien" in name or "pearl" in name:
        tier = max(tier, 4)
    if "a_weapons_unique" in path:
        return tier >= 3
    return tier >= 4


def score_part_quality(
    type_text: str, manufacturer: str, balance_path: str, parts: dict[str, str]
) -> tuple[int, int, list[str]]:
    """Return (score, maximum, names of the missing points)."""
    type_text = type_text.lower()
    maker = manufacturer.lower()
    is_smg = "smg" in type_text
    is_pistol = "pistol" in type_text
    is_sniper = "sniper" in type_text
    is_rifle = "assault" in type_text
    is_shotgun = "shotgun" in type_text
    is_launcher = "launcher" in type_text
    is_tediore = maker == "tediore"

    points: list[tuple[str, bool]] = []

    has_accessory = False
    for slot in ("Accessory1PartDefinition", "Accessory2PartDefinition"):
        path = parts.get(slot, "")
        if path and not path.lower().endswith("_none"):
            has_accessory = True
    points.append(("accessory", has_accessory))
    points.append(("rarity", _rarity_point(balance_path)))

    # Barrel
    barrel = parts.get("BarrelPartDefinition", "")
    barrel_makers = _part_makers(barrel)
    etech = "alien" in barrel.lower()
    if not (is_tediore and is_shotgun):
        if is_tediore and (is_pistol or is_launcher):
            # The Tediore barrel has no bonus here; anything else does.
            good = bool(barrel) and "tediore" not in barrel_makers
        elif is_smg and maker == "hyperion":
            good = maker in barrel_makers  # E-Tech gives reverse recoil here
        else:
            good = maker in barrel_makers or etech
            if _is_unique_path(balance_path) and _has_special_barrel_name(barrel):
                good = True  # fixed barrel that makes the unique gun what it is
            if is_rifle and "minigun" in barrel.lower():
                good = True
            elif is_rifle and maker == "dahl" and "vladof" in barrel_makers:
                good = True
            elif is_pistol and maker == "jakobs" and "vladof" in barrel_makers:
                good = True
            elif is_shotgun and maker == "jakobs" and "hyperion" in barrel_makers:
                good = True
        points.append(("barrel", good))

    # Grip
    grip = parts.get("GripPartDefinition", "")
    grip_makers = _part_makers(grip)
    if is_tediore and is_launcher:
        good = bool(grip) and "tediore" not in grip_makers
    else:
        good = maker in grip_makers
    points.append(("grip", good))

    # Sight (launchers have no useful sights)
    if not is_launcher:
        sight_makers = _part_makers(parts.get("SightPartDefinition", ""))
        wanted = "hyperion" if is_smg else "jakobs"
        points.append(("sight", wanted in sight_makers))

    # Stock
    stock_makers = _part_makers(parts.get("StockPartDefinition", ""))
    if is_smg or (is_sniper and maker == "dahl"):
        if maker == "dahl":
            points.append(("stock", "dahl" in stock_makers))
        else:
            points.append(("stock", "bandit" not in stock_makers))
    elif is_launcher:
        points.append(("stock", "tediore" not in stock_makers))

    score = sum(1 for _, ok in points if ok)
    missing = [name for name, ok in points if not ok]
    return score, len(points), missing


def _get_part_quality(weapon: UObject) -> tuple[int, int, list[str]] | None:
    """Part quality of a weapon, or None if it can't be worked out."""
    try:
        data = weapon.DefinitionData
        parts: dict[str, str] = {}
        for slot in (
            "BarrelPartDefinition",
            "GripPartDefinition",
            "SightPartDefinition",
            "StockPartDefinition",
            "Accessory1PartDefinition",
            "Accessory2PartDefinition",
        ):
            try:
                part = getattr(data, slot)
                parts[slot] = str(part.PathName(part)) if part is not None else ""
            except Exception:
                parts[slot] = ""
        weapon_type = data.WeaponTypeDefinition
        type_text = str(weapon_type.PathName(weapon_type))
        balance = data.BalanceDefinition
        balance_path = str(balance.PathName(balance)) if balance is not None else ""
        return score_part_quality(
            type_text, _get_manufacturer_name(weapon), balance_path, parts
        )
    except Exception:
        return None


# --- Display ---


_dumped_weapons: set[str] = set()


class DpsReadout(NamedTuple):
    """Everything needed to display a weapon's DPS."""

    dps: float
    crit_dps: float | None
    has_nonstandard_bpd: bool = False
    element_mult: float = 1.0
    fire_rate_cap: float = 0.0
    spin_up: bool = False
    extra_shots: bool = False
    reload_explosion: bool = False
    # Set when dps/crit_dps are for aimed burst fire; these are the hip fire values.
    hip_dps: float | None = None
    hip_crit_dps: float | None = None
    splash_scale: float = 0.0
    pure_splash: bool = False
    early_throw: bool = False
    crit_mult: float = 1.0
    crit_dpp: float | None = None
    press_shots: float = 0.0
    throw_damage: float | None = None
    quality: tuple[int, int, list[str]] | None = None


def _crit_damage_per_press(stats: dict[str, float | bool]) -> float | None:
    """Damage of one trigger pull if every shot crits, or None if it does not apply.

    Only for weapons that fire one shot per pull or a burst while aiming. Splash
    damage cannot crit, and extra shots add to the bullets fired per cycle.
    """
    shots = float(stats.get("press_shots", 0.0))
    crit_mult = float(stats["crit_mult"])
    if shots <= 0 or bool(stats["pure_splash"]) or crit_mult == 1.0:
        return None
    single = (
        float(stats["damage"])
        * max(float(stats["projectiles"]), 1.0)
        * float(stats.get("element_mult", 1.0))
    )
    splash = single * float(stats.get("splash_scale", 0.0))
    bullets = shots * (1.0 + float(stats.get("extra_shots_applied", 0.0)))
    return bullets * (single * crit_mult + splash)


def _dps_numbers(stats: dict[str, float | bool]) -> tuple[float, float | None] | None:
    """Return (dps, crit_dps) for a set of weapon stats, or None."""
    result = calc_dps(stats)
    if result is None:
        return None

    impact_dps, splash_dps = result
    element_mult = float(stats.get("element_mult", 1.0))
    impact_dps *= element_mult
    splash_dps *= element_mult
    total_dps = impact_dps + splash_dps
    crit_mult = float(stats["crit_mult"])

    if bool(stats["pure_splash"]):
        crit_dps = None
    elif crit_mult != 1.0:
        # Only impact damage can crit, splash cannot
        crit_dps = impact_dps * crit_mult + splash_dps
    else:
        crit_dps = None
    return total_dps, crit_dps


def compute_readout(weapon: UObject, dump_debug: bool = True) -> DpsReadout | None:
    """Work out the DPS readout for a weapon, or None if it can't be done."""
    stats = get_weapon_stats(weapon)
    if debug_logging.value and dump_debug:
        # Dump each weapon only once per game session, so highlighting the
        # same gun repeatedly does not flood the log.
        weapon_id = _path(weapon)
        if weapon_id not in _dumped_weapons:
            _dumped_weapons.add(weapon_id)
            debug_dump_weapon(weapon, stats)
            _log(f"[DPS debug] part quality (score, max, missing): {_get_part_quality(weapon)}")

    hip = _dps_numbers(stats)
    if hip is None:
        return None
    total_dps, crit_dps = hip
    hip_dps = hip_crit_dps = None

    # Aimed burst fire: show that as the main figure, with hip fire in brackets.
    if float(stats.get("aimed_rate", 0.0)) > 0:
        aimed_stats = dict(stats)
        aimed_stats["fire_rate"] = float(stats["aimed_rate"])
        aimed = _dps_numbers(aimed_stats)
        if aimed is not None:
            hip_dps, hip_crit_dps = total_dps, crit_dps
            total_dps, crit_dps = aimed

    return DpsReadout(
        dps=total_dps,
        crit_dps=crit_dps,
        has_nonstandard_bpd=bool(stats["has_bpd"]),
        element_mult=float(stats.get("element_mult", 1.0)),
        fire_rate_cap=float(stats.get("fire_rate_cap", 0.0)),
        spin_up=float(stats.get("spin_up_duration", 0.0)) > 0,
        extra_shots=float(stats.get("extra_shots_applied", 0.0)) > 0,
        reload_explosion=float(stats.get("reload_explosion_damage", 0.0)) > 0,
        hip_dps=hip_dps,
        hip_crit_dps=hip_crit_dps,
        splash_scale=float(stats.get("splash_scale", 0.0)),
        pure_splash=bool(stats["pure_splash"]),
        early_throw=float(stats.get("reload_after_shots", 0.0)) > 0,
        crit_mult=float(stats["crit_mult"]),
        crit_dpp=_crit_damage_per_press(stats),
        press_shots=float(stats.get("press_shots", 0.0)),
        throw_damage=(
            float(stats["throw_damage"]) * float(stats.get("element_mult", 1.0))
            if float(stats.get("throw_damage", 0.0)) > 0
            else None
        ),
        quality=_get_part_quality(weapon) if show_part_quality.value else None,
    )


def _diff_text(diff: float) -> str:
    """Coloured +/- difference for the item card, or nothing if negligible."""
    if abs(diff) < 0.5:
        return ""
    color = "#33ff33" if diff > 0 else "#ff3333"
    sign = "+" if diff > 0 else "-"
    return f" <font color='{color}'>({sign}{abs(diff):,.0f})</font>"


def _format_multiplier(value: float) -> str:
    """A multiplier with up to 3 decimals and at least 1 (2.0, 2.5, 1.667)."""
    text = f"{value:.3f}".rstrip("0")
    return text + "0" if text.endswith(".") else text


def _dps_lines(readout: DpsReadout, compare: DpsReadout | None = None) -> list[str]:
    """The DPS lines shared by the popup and the item card.

    Pass `compare` (card only) to append the colour-coded difference against
    another weapon's readout. Notes in brackets are only added when "Show Extra
    Details" is on.
    """
    warning = " (!)" if readout.has_nonstandard_bpd and show_warning_marker.value else ""
    details = show_extra_details.value

    hip_note = hip_crit_note = ""
    notes: list[str] = []
    if details:
        clicks = (
            f" at {readout.fire_rate_cap:g} clicks/s" if readout.fire_rate_cap > 0 else ""
        )
        if readout.hip_dps is not None:
            # The click rate limits hip fire, so it belongs in the hip bracket.
            hip_note = f" (hip {readout.hip_dps:,.0f}{clicks})"
            if readout.hip_crit_dps is not None:
                hip_crit_note = f" (hip {readout.hip_crit_dps:,.0f})"
        elif readout.fire_rate_cap > 0:
            notes.append(f"({readout.fire_rate_cap:g} clicks/s)")
        if readout.spin_up:
            notes.append("(spin-up)")
        if readout.extra_shots:
            notes.append("(extra shots)")
        if readout.element_mult != 1.0:
            notes.append(f"(element x{_format_multiplier(readout.element_mult)})")
        if show_splash_info.value:
            if readout.pure_splash:
                notes.append("(all splash)")
            elif readout.splash_scale > 0:
                notes.append(f"(splash {readout.splash_scale * 100:.0f}%)")
        if readout.reload_explosion:
            notes.append("(reload explosion, early throw)" if readout.early_throw else "(reload explosion)")
    notes_text = "".join(f" {note}" for note in notes)

    dps_diff = _diff_text(readout.dps - compare.dps) if compare is not None else ""
    lines = [f"DPS: {readout.dps:,.0f}{dps_diff}{hip_note}{notes_text}{warning}"]
    if readout.crit_dps is not None:
        crit_diff = ""
        if compare is not None and compare.crit_dps is not None:
            crit_diff = _diff_text(readout.crit_dps - compare.crit_dps)
        crit_mult_note = f" (x{_format_multiplier(readout.crit_mult)})" if details else ""
        lines.append(
            f"Crit DPS: {readout.crit_dps:,.0f}{crit_diff}{hip_crit_note}{crit_mult_note}{warning}"
        )
    if show_crit_dpp.value and readout.crit_dpp is not None:
        dpp_diff = ""
        if compare is not None and compare.crit_dpp is not None:
            dpp_diff = _diff_text(readout.crit_dpp - compare.crit_dpp)
        burst_note = (
            f" (burst of {readout.press_shots:g})"
            if details and readout.press_shots > 1
            else ""
        )
        lines.append(f"Crit DPP: {readout.crit_dpp:,.0f}{dpp_diff}{burst_note}")
    if show_damage_per_throw.value and readout.throw_damage is not None:
        dpt_diff = ""
        if compare is not None and compare.throw_damage is not None:
            dpt_diff = _diff_text(readout.throw_damage - compare.throw_damage)
        lines.append(f"DPT: {readout.throw_damage:,.0f}{dpt_diff}")
    if readout.quality is not None:
        score, maximum, missing = readout.quality
        missing_note = f" (missing: {', '.join(missing)})" if details and missing else ""
        lines.append(f"Quality: {score}/{maximum}{missing_note}")
    return lines


def _format_card_text(readout: DpsReadout, compare: DpsReadout | None = None) -> str:
    """DPS as bullet lines in the same style as the card's own bonus text."""
    return "".join(
        f"\u2022 <font color='#ffffff'>{line}</font>\n"
        for line in _dps_lines(readout, compare)
    )


def _show_popup(readout: DpsReadout) -> None:
    pc = get_pc()
    if pc is None:
        return
    text = "\n".join(_dps_lines(readout))
    try:
        movie = pc.myHUD.HUDMovie
        if movie is not None:
            movie.AddTrainingText(
                text,
                "Weapon Stats",
                display_duration.value,
                unrealsdk.make_struct("Color"),
                "",
                False,
                0,
                pc.PlayerReplicationInfo,
                True,
                0,
                0,
            )
    except Exception:
        pass


# --- Hooks ---
#
# The item card builds itself inside SetItemCardEx by calling SetCardUIStats,
# SetTopStat (the five stat rows), SetTitle, SetFunStats (the bullet text
# under the stats), SetValue, SetLevelRequirement and SetHeight, in that
# order. So:
#   1. PRE SetItemCardEx:  work out the DPS for the weapon being shown.
#   2. PRE SetFunStats:    put the DPS lines at the top of the bullet text.
#   3. POST SetItemCardEx: show the popup, and as a fallback add the lines
#                          ourselves if SetFunStats was never called.

_current_readout: DpsReadout | None = None
_pending_card_text: str | None = None
_original_fun_stats: str | None = None
_in_card_update = False


def _card_log(msg: str) -> None:
    if debug_logging.value:
        _log(f"[DPS card] {msg}")


@hook("WillowGame.ItemCardGFxObject:SetItemCardEx", Type.PRE)
def _on_set_item_card_pre(
    _obj: UObject,
    args: WrappedStruct,
    _ret: Any,
    _func: BoundFunction,
) -> None:
    global _current_readout, _pending_card_text, _original_fun_stats
    _current_readout = None
    _pending_card_text = None
    _original_fun_stats = None

    try:
        item = args.InventoryItem
        if item is None or item.Class.Name != "WillowWeapon":
            return
        readout = compute_readout(item)
    except Exception as e:
        _card_log(f"PRE SetItemCardEx failed: {type(e).__name__}: {e}")
        return

    compare_readout: DpsReadout | None = None
    if readout is not None and show_dps_comparison.value:
        try:
            compare_item = args.CompareAgainstInventoryItem
            if compare_item is not None and compare_item.Class.Name == "WillowWeapon":
                compare_readout = compute_readout(compare_item, dump_debug=False)
        except Exception as e:
            _card_log(f"comparison failed: {type(e).__name__}: {e}")

    _current_readout = readout
    if readout is not None and show_dps_on_card.value:
        _pending_card_text = _format_card_text(readout, compare_readout)
    _card_log(
        f"PRE SetItemCardEx: readout={readout is not None},"
        f" compared={compare_readout is not None},"
        f" card text queued={_pending_card_text is not None}"
    )


@hook("WillowGame.ItemCardGFxObject:SetFunStats", Type.PRE)
def _on_set_fun_stats(
    _obj: UObject,
    args: WrappedStruct,
    _ret: Any,
    _func: BoundFunction,
) -> None:
    global _original_fun_stats
    if _in_card_update or not _pending_card_text:
        return
    try:
        original = str(args.FunStatsText)
    except Exception as e:
        _card_log(f"SetFunStats: could not read text: {type(e).__name__}: {e}")
        return
    _original_fun_stats = original
    # First attempt: change the text as the card receives it.
    try:
        args.FunStatsText = _pending_card_text + original
        _card_log("SetFunStats: text replaced in the call arguments")
    except Exception as e:
        _card_log(f"SetFunStats: could not change text: {type(e).__name__}: {e}")


@hook("WillowGame.ItemCardGFxObject:SetItemCardEx", Type.POST)
def _on_set_item_card(
    _obj: UObject,
    _args: WrappedStruct,
    _ret: Any,
    _func: BoundFunction,
) -> None:
    global _current_readout, _pending_card_text, _original_fun_stats
    global _in_card_update
    readout = _current_readout
    card_text = _pending_card_text
    original = _original_fun_stats
    _current_readout = None
    _pending_card_text = None
    _original_fun_stats = None

    if readout is None:
        return

    # Second attempt: once the card has finished building, set the bullet
    # text again with our lines on top. This produces the same text as the
    # first attempt, so it is harmless if that already worked, and it fixes
    # the card if the game ignored the change to the arguments.
    if card_text:
        _in_card_update = True
        try:
            _obj.SetFunStats(card_text + (original or ""))
            _obj.SetHeight()
            _card_log("POST SetItemCardEx: card text set again and height updated")
        except Exception as e:
            _card_log(f"POST SetItemCardEx: update failed: {type(e).__name__}: {e}")
        finally:
            _in_card_update = False

    if show_dps_popup.value:
        _show_popup(readout)


# --- Shot Timing Log (debug only) ---
#
# Records a timestamp for every shot the player's weapon fires, plus the
# barrel's current spin-up amount, so the real firing pattern can be measured
# instead of timed by hand. The function names below are the usual Unreal
# Engine 3 firing functions; any that do not exist in this game are simply
# never called. Only active while "Debug Logging" is enabled.

_SHOT_LOG_LIMIT = 8000
_SHOT_FUNCTIONS = (
    "Engine.Weapon:StartFire",
    "Engine.Weapon:StopFire",
    "Engine.Weapon:ConsumeAmmo",
    "Engine.Weapon:FireAmmunition",
    "Engine.Weapon:InstantFire",
    "Engine.Weapon:ProjectileFire",
    "Engine.Weapon:CustomFire",
    "WillowGame.WillowWeapon:StartFire",
    "WillowGame.WillowWeapon:StopFire",
    "WillowGame.WillowWeapon:ConsumeAmmo",
    "WillowGame.WillowWeapon:FireAmmunition",
    "WillowGame.WillowWeapon:InstantFire",
    "WillowGame.WillowWeapon:ProjectileFire",
    # Reload start/finish (names guessed; harmless if they do not exist)
    "WillowGame.WillowWeapon:BeginReload",
    "WillowGame.WillowWeapon:StartReload",
    "WillowGame.WillowWeapon:Reload",
    "WillowGame.WillowWeapon:FinishReload",
    "WillowGame.WillowWeapon:ReloadComplete",
)
_shot_log_count = 0
_shot_log_start: float | None = None


def _make_shot_logger(name: str):
    def _logger(obj, _args, _ret, _func) -> None:
        global _shot_log_count, _shot_log_start
        if not debug_logging.value or _shot_log_count >= _SHOT_LOG_LIMIT:
            return
        try:
            if obj != get_pc().Pawn.Weapon:
                return  # someone else's weapon
        except Exception:
            pass
        _shot_log_count += 1
        now = time.perf_counter()
        if _shot_log_start is None:
            _shot_log_start = now
        try:
            spin = f"{float(obj.BarrelSpinUpPercent):.3f}"
        except Exception:
            spin = "?"
        state = []
        for field in (
            "ZoomState", "bBurstDelayActive", "AutomaticBurstCount",
            "BurstInterval", "CurrentBurstShotCount",
        ):
            try:
                state.append(f"{field}={_short(getattr(obj, field), 60)}")
            except Exception:
                state.append(f"{field}=?")
        weapon_label = _path(obj).rsplit(".", 1)[-1]
        _log(
            f"[DPS shot] t={now - _shot_log_start:8.3f}s {weapon_label} {name}"
            f" spin={spin} {' '.join(state)}"
        )

    return _logger


def _register_shot_loggers() -> None:
    for function_name in _SHOT_FUNCTIONS:
        try:
            unrealsdk.hooks.add_hook(
                function_name,
                Type.PRE,
                f"GunDPS_shot_{function_name}",
                _make_shot_logger(function_name.split(":")[-1]),
            )
        except Exception as e:
            _log(f"[DPS shot] could not hook {function_name}: {type(e).__name__}: {e}")


_register_shot_loggers()


# --- Build Mod ---

mod = build_mod(
    options=[
        show_extra_details,
        show_splash_info,
        show_warning_marker,
        show_dps_on_card,
        show_crit_dpp,
        show_damage_per_throw,
        show_part_quality,
        show_dps_comparison,
        show_dps_popup,
        display_duration,
        assume_vanilla_bpds,
        assume_optimal_element,
        assume_new_game_plus,
        include_barrel_spin_up,
        include_extra_shots,
        include_tediore_reload,
        tediore_throw_early,
        show_aimed_bursts,
        limit_jakobs_fire_rate,
        jakobs_clicks_per_second,
        debug_logging,
        debug_short_dump,
    ],
)
