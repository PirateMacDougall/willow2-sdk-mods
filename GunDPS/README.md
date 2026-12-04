This is a Claude cuckcoded version of Sean A W's GunDPS mod for Borderlands 2.

It features the following fixes and changes:

# Fixes:

- Splash damage calculation
- Fixed Dart pistols and other non standard pure splash weapons
- Fixed Jakobs revolvers and other non standard crit damage scaled weapons

# New Features:

- Has a more complex debugging mode
- Has an option to automatically calculate incendiary and corrosive weapons as 1.5x or 1.75x because you'd never use these weapons on suboptimal targets ideally
- Has an option to set an override for the "firerate" of Jakobs Pistols, Assault Rifles and Shotguns because without it they show stupidly high DPS that's unrelated to what you'd actually get
- Has an option to display the stats on the weapon cards
- Has an option to display comparisons on the stats on the weapon cards, green with + and red with -, reminiscent of how other stats normally compare with the green and red arrows
- Added accounting for assault rifle Vladof barrel spool up to the DPS
- Added "extra shot" calculation, it accounts for when guns have a chance to fire two shots back to back (such as seen on the "Sputtering" prefix'd Vladof minigun barrelled Torgue assault rifles and "Double Tap" prefix'd Vladof barrelled Dahl assault rifles) and incorporates that into the average DPS
- Added Tediore empty magazine reload to their DPS
- Added Tediore single shot fired reload damage display options - both as a DPS and single throws
- Added Dahl burst and hip fire DPS
- Added options to show the splash and crit damage modifiers on the display
- Added a master toggle option to turn all damage modifier displays off to clean up the display for if "DPS: x,xxx (hip: x,xxx) (7 shots/s) (spin-up) (extra shots) (element x1.75) (splash 50%) (reload explosion, early throw)" is starting to feel a little cumbersome to you too and you want to return to the old world of "DPS: x,xxx" and still have the maths calculated based on all that stuff without needing to see it all listed everytime
- Added an optional "Crit Damage Per Press" line for people that like using weapons like Dahl and Jakobs more for 1 shot 1 kill headshot gameplay. Obviously Dahl weapons are 1 burst instead of 1 shot so it's per press rather than per shot. This line also tells you the burst length for burst fire guns.
- Added an optional weapon quality display for weapon grinding. It is designed to tell you how good a roll you got on any given weapon. It mostly goes off of parts matching the manufacturer of the body but it accounts for some other stuff like Vladof minigun and E-tech barrels also being good rolls and Tediore parts often being bad rolls even on Tediore guns.

# Downsides vs Sean A W's original:
- It's AI
- It's significantly larger than his was

# **From here on down everything is a slightly updated version of the old readme from Sean A W's version of the mod:**

# Gun DPS

Displays a DPS estimate for weapons, shown as a HUD notification whenever you view a weapon's item card. The DPS can also be shown on weapon item cards. The formula can be customised if you know how to write Python.

## How It Works

**DPS** is calculated from card damage, fire rate, mag size, shot cost, and reload time. Splash damage is detected from `Behavior_Explode` instances in the weapon's BPDs and added on top of impact damage.

**Crit DPS** is shown when the weapon's parts give it a crit bonus. Only the impact portion of damage can crit - splash damage cannot. Weapons that deal pure splash (e.g. rocket launchers) hide the crit line entirely.

**`(!)` warning** appears when the mod detects unknown DPS-affecting behaviors in the weapon's BPDs (free shots, ammo return, bullet splitting, etc.). Cosmetic behaviors (visuals, zoom, elemental effects) are filtered out. Weapons with a `CustomFiringModeDefinition` on any part are also flagged since these indicate non-standard projectile behaviour.

**Infinite magazine** weapons (shot cost of 0) are handled correctly - reload time is ignored and DPS simplifies to `damage * projectiles * fire_rate`.

## Crit Formula

Crit multiplier uses the attribute formula from bl2.parts:

```
crit_mult = (2 + PreAdd) * (1 + PosScale) / (1 - NegScale) + PostAdd
```

Positive and negative Scale bonuses from weapon parts are bucketed separately: positive values multiply up in the numerator, negative values divide in the denominator.

## Splash Damage - This section is incorrect for this version of the mod however I am not fully understanding of how Claude fixed it so I'm leaving the old text here from Sean's version of the mod

Splash scale is read at runtime from `Behavior_Explode.DamageFormula.BaseValueScaleConstant` in the weapon's BPDs. For example, a Maliwan pistol has a scale of 0.8 (80% of card damage as additional splash), while a Torgue pistol has 1.0 (100%).

Total DPS and Crit DPS account for this:

```
total_dps = impact_dps + splash_dps
crit_dps  = impact_dps * crit_mult + splash_dps
```

## Options

Original options:
- **Display Duration** - How long the notification stays on screen (1-10 seconds).
- **Assume Vanilla BPDs** (off by default) - Applies known corrections for unmodded weapon archetypes. Currently handles:
  - Vladof launchers: effective mag size x1.5 (every 3rd shot is free)
  - Torgue AR barrels: treated as pure splash (grenades, cannot crit)

  Disable this if you have mods that rework weapon archetypes.

New options:
- **Show Extra Details** - Add notes in brackets after the DPS (hip fire, element, crit, extra shots, splash...). Off gives a plain 'DPS: x,xxx'.
- **Show Splash Info** - Show splash damage as a percentage of card damage in the extra details. It is on top of the listed damage.
- **Show Warning Marker (!)** - Mark weapons with unusual behaviours the mod may not fully account for with (!). Shown even without extra details.
- **Show DPS On Item Card** - Add the DPS lines to the bonus text on weapon item cards.
- **Show Crit Damage Per Press** (off by default) - Add a 'Crit DPP' line: damage of one trigger pull if every shot crits. For single-shot weapons and aimed bursts.
- **Show Damage Per Throw** (off by default) - Tediore guns: add a 'DPT' line, the explosion damage of firing one shot and then reloading (throwing) the gun.
- **Show Part Quality** (off by default) - Add a 'Quality' line scoring the gun's parts (accessory, rarity, barrel, grip, sight, stock) to help when farming copies.
- **Show DPS Comparison** - When comparing weapons, show the DPS difference on the item card: green (+) if higher, red (-) if lower.
- **Show DPS Popup** - Also show the DPS as a temporary popup when viewing a weapon.
- **Assume Optimal Element Target** (off by default) - Show incendiary guns as if hitting flesh and corrosive guns as if hitting armor, with the elemental bonus applied.
- **Assume New Game+** - Element bonus for 'Assume Optimal Element Target'. On: 1.75x (True/Ultimate Vault Hunter). Off: 1.5x (Normal).
- **Include Barrel Spin-Up** - Spinning barrels (e.g. Vladof) start slow. On: DPS includes the slow start, assuming the trigger is held all magazine.
- **Include Extra Shots** - Some weapons may fire an extra bullet with a shot, using extra ammo. On: DPS includes the average effect.
- **Include Tediore Reload Explosion** - Tediore guns explode when thrown on reload. On: DPS includes the explosion of an empty-magazine reload hitting the head.
- **Throw Tediore Guns After First Shot** (off by default) - Tediore explosions grow with ammo left. On: DPS assumes you fire one shot, then reload, instead of emptying the magazine.
- **Show Aimed Burst DPS** - Dahl guns burst-fire while aiming. On: main DPS is the aimed burst DPS, with hip fire in brackets. Pauses are estimated.
- **Limit Semi-Automatic Fire Rate** - Semi-automatic guns can't reach their listed fire rate. On: DPS uses your Clicks Per Second if it is lower.
- **Clicks Per Second** (7 by default) - Estimated trigger pulls per second for semi-automatic weapons.
- **Debug Logging** (off by default) - Write weapon diagnostics to the console log when a weapon card is shown. Leave off for normal use.
- **Short Debug Dump** - With Debug Logging on, log only key values for each weapon, not the very long full dump. Off gives the full dump.

**CAUTION** - Do not turn Debug Logging on unless you are trying to identify something, it causes a lag spike every single time you look at a gun.

## Custom Formulas

The default formula is:

```
impact_dps = (damage * projectiles * fire_rate * shots_per_mag)
           / (fire_rate * reload_time + shots_per_mag)
splash_dps = impact_dps * splash_scale
```

To use your own formula, edit the `calc_dps()` function in `__init__.py`. It receives a stats dict from `get_weapon_stats()` and should return a `(impact_dps, splash_dps)` tuple or `None`.

### Available Stats

The stats dict contains resolved attribute values for the weapon being viewed:

| Key | Type | Description |
|-----|------|-------------|
| `damage` | float | Card damage per projectile |
| `fire_interval` | float | Seconds between shots |
| `fire_rate` | float | Shots per second (derived: `1 / fire_interval`) |
| `mag_size` | float | Magazine capacity |
| `reload_time` | float | Reload time in seconds (set to 0 when `shot_cost` is 0) |
| `projectiles` | float | Projectiles per shot (pellet count) |
| `shot_cost` | float | Ammo consumed per shot (0 means infinite mag) |
| `crit_mult` | float | Crit multiplier from the bl2.parts formula |
| `splash_scale` | float | Fraction of card damage as additional splash (0.0 = none) |
| `has_bpd` | bool | True if unknown DPS-affecting behaviors were found |
| `pure_splash` | bool | True if ALL card damage is splash (e.g. rockets) |
| `spread` | float | Weapon spread (accuracy cone in degrees) |
| `melee_damage` | float | Melee override damage |
| `status_effect_damage` | float | Elemental DoT damage |
| `status_effect_chance` | float | Elemental proc chance modifier |
| `burst_count` | float | Shots per burst (burst-fire weapons) |
| `burst_interval` | float | Delay between bursts |
| `extra_shot_chance` | float | Chance to fire an extra shot |
| `projectile_speed` | float | Projectile speed multiplier |
| `ricochets` | float | Additional ricochet count |
| `equip_time` | float | Weapon swap-in time |
| `zoom_fov` | float | ADS zoom FOV |
| `knockback` | float | Knockback force |

### Example: Custom Formula

```python
def calc_dps(stats: dict[str, float | bool]) -> tuple[float, float] | None:
    """Example: penalise DPS based on weapon spread (accuracy cone in degrees).

    A tighter spread (lower value) means more of your damage actually lands.
    This applies a simple accuracy factor: 1.0 at spread 0, falling off as
    spread increases.
    """
    fire_rate = stats["fire_rate"]
    mag_size = stats["mag_size"]
    shot_cost = stats["shot_cost"]
    reload_time = stats["reload_time"]
    damage = stats["damage"]
    projectile_count = stats["projectiles"]
    spread = stats["spread"]
    splash_scale = float(stats.get("splash_scale", 0.0))

    if fire_rate <= 0 or mag_size <= 0:
        return None

    shots_per_mag = mag_size / shot_cost
    single_shot_damage = damage * max(projectile_count, 1.0)

    time_per_mag_cycle = fire_rate * reload_time + shots_per_mag
    if time_per_mag_cycle <= 0:
        return None

    raw_dps = (single_shot_damage * fire_rate * shots_per_mag) / time_per_mag_cycle

    # Scale DPS down by spread - a sniper (~0.5) keeps ~67% of its DPS,
    # a wide shotgun (~10) keeps only ~9%.
    accuracy_factor = 1.0 / (1.0 + spread)
    impact_dps = raw_dps * accuracy_factor
    splash_dps = impact_dps * splash_scale

    return impact_dps, splash_dps
```

To add new attributes, add their `AttributeDefinition` path to the `WEAPON_ATTRIBUTES` dict. You can find all available attributes by running `scripts/dps_find_attrs.py` with `pyexec`.

## Debugging

Run `scripts/dps_debug_weapon.py` with `pyexec` to hook into weapon card views and print detailed info about BPDs, behaviors, fire types, and custom firing modes for every weapon you inspect.
Alternatively enable the debugger in the mod options and you will get logs of everything the mod sees. Don't leave this on, it causes a freeze every single time you highlight any gun at all with it on.

## Credits

- **Lootlemon** (https://www.lootlemon.com/tools/dps-calculator) - DPS formula used as the basis for calculation.
- **bl2.parts** (https://bl2.parts/calculations/) - Attribute resolution formula showing how positive and negative Scale bonuses are applied differently. Credit to the many modders who reversed the game to document these equations.
- **Vault Hunter Hub** (https://vaulthunter.info/borderlands-tps/guides/damage-formula) - Damage and crit formula breakdowns, confirming how splash damage and crit interact.
- **Sean A W** (https://github.com/Sean-A-W) - Original creator of the mod, this wouldn't exist at all in any shape or form without him, nor would this updated version exist if he hadn't consented to allowing me to post it.
- **Claude** - (https://claude.ai/) - Fixing the splash damage calculation in the mod and helping to implement all the newer features.
- **Me/PirateMacDougall** - Ideas for the new features, outside of that I just acted as a human agent for Claude tbh, I would test everything in game because Claude couldn't. I cannot code and I do not want it misunderstood how little I contributed compared to Sean A W.

## Stuff that needs checking

- How other extra-shot guns work, there were inconsistencies found with the Lascaux's "60%" extra shot chance and the fact that in testing it only gave about 24% extra shots.
- How the Vladof minigun barrel spool up maths works when it's not standard. Things like other Vladof parts and unique properties (such as the legendary effect of the Shredifier) can alter the spool up and down speeds and it's not been checked that the mod correctly accounts for that stuff yet. It should, I just haven't confirmed that it does.
- The mod also doesn't check for corrosive weapons the same way it does for incendiary weapons because I only had incendiary in my inventory during testing and had to guess for corrosive so there could be bugs there too.
