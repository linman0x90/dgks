import os
import sys
from lupa import lua51

from names_prelude import REPO
src = lambda f: open(f"{REPO}/{f}", encoding="utf-8").read()
import names_prelude; src = names_prelude.wrap(src, REPO)
HERE = os.path.dirname(os.path.abspath(__file__))
death_src = open(HERE + "/test_death.py").read().split("fails = 0")[0]
exec(death_src)  # make(): dgks.lua with retail stubs (historyPve = true there)

fails = 0


def check(label, cond, extra=""):
    global fails
    fails += not cond
    print(("PASS " if cond else "FAIL ") + label, extra)


def setup(L):
    L.execute(r'''
dgks.db.profile.historyPve = nil  -- the default: PvP only
SEEN = { ["Zed-Other"] = true }
dgks.Players.Lookup = function(_, name) if SEEN[name] then return { guid = "Player-2-ZED" } end end
INSTANCE = "none"
IsInInstance = function() return INSTANCE ~= "none", INSTANCE end
''')


def die(L, setup_code):
    L.execute("RECORDS, PRINTS, TIMERS = {}, {}, {}")
    L.execute(setup_code)
    L.execute("FIRE('PLAYER_DEAD'); RUN_TIMERS()")
    return [r["o"] for r in L.eval("RECORDS").values()]


L = make()
setup(L)
check("default: PvE logging is off", L.eval("dgks.db.profile.historyPve") is None and L.eval("dgks:LogsPvE()") is False)

# ---------- Deaths (retail: Death Recap names only) ----------
check("killed by an NPC in the open world: not logged", die(L, "RECAP = { { sourceName = 'Kobold Miner' } }") == [])
check("killed by a player we saw nearby: logged", die(L, "RECAP = { { sourceName = 'Zed-Other' } }") == ["Zed-Other"])
check("likely killer (an enemy player targeting us): logged",
      die(L, "RECAP = { { sourceName = SECRET } }; UNITS = { nameplate1 = { player = true, enemy = true, targetsMe = true, name = 'Ann', realm = 'Other', guid = 'Player-4-ANN' } }") == ["Ann-Other"])
L.execute("UNITS = {}")
check("environment (falling): not logged", die(L, "RECAP = { { amount = 5000 } }") == [])
check("killer hidden in a dungeon: not logged", die(L, "INSTANCE = 'party'; RECAP = { { sourceName = SECRET } }") == [])
check("killer hidden in a battleground: logged", die(L, "INSTANCE = 'pvp'; RECAP = { { sourceName = SECRET } }") == ["Hidden by the game"])
check("unseen killer name in an arena: logged", die(L, "INSTANCE = 'arena'; RECAP = { { sourceName = 'Rex-Far' } }") == ["Rex-Far"])
L.execute("INSTANCE = 'none'")
check("death recap still opens for an unlogged death", L.eval("(function() LASTRECAP = nil; dgks:PlayerDeath('Kobold Miner') return LASTRECAP end)()") is not None)

# With PvE logging on, everything is logged
L.execute("dgks.db.profile.historyPve = true")
check("PvE on: NPC death logged", die(L, "RECAP = { { sourceName = 'Kobold Miner' } }") == ["Kobold Miner"])
check("PvE on: environment logged", die(L, "RECAP = { { amount = 5000 } }") == ["Environment"])
L.execute("dgks.db.profile.historyPve = nil")

# ---------- Kills ----------
L.execute(r'''
TX = {}
REAL_TX = dgks.KillshotTX
function dgks:KillshotTX(v, t, g) TX[#TX+1] = v; REAL_TX(self, v, t, g) end
function dgks:ProcessKillshot() end
function dgks:Serialize() return "x" end
function dgks:SendCM() end
dgks.db.profile.kstextM = { "a", "b", "c" }
GetPlayerInfoByGUID = function(g)
  if g == "Player-2-ZED" then return "Mage", "MAGE", "Human", "Human", 2, "Zed", "Other" end
  if g == "Player-1-ME" then return "Warrior", "WARRIOR", "Human", "Human", 2, "Me", "Realm" end
end
UnitNameFromGUID = function(g) if g == "Creature-0-1-2-3-4-5" then return "Kobold Miner" end end
''')


def kill(target, setup_code=""):
    L.execute("RECORDS, TX = {}, {}")
    L.execute(setup_code)
    L.execute(f"FIRE('PARTY_KILL', 'Player-1-ME', '{target}')")
    return [r["o"] for r in L.eval("RECORDS").values()], list(L.eval("TX").values())


check("player kill: announced and logged", kill("Player-2-ZED") == (["Zed"], ["Zed"]))
check("NPC kill, defaults: neither announced nor logged", kill("Creature-0-1-2-3-4-5") == ([], []))
check("NPC kill, PvE logging on: logged quietly (no announcement)",
      kill("Creature-0-1-2-3-4-5", "dgks.db.profile.historyPve = true; NOW = NOW + 5") == (["Kobold Miner"], []))
check("NPC kill, NPC killshots on but PvE logging off: announced, not logged",
      kill("Creature-0-1-2-3-4-5", "dgks.db.profile.historyPve = nil; dgks.db.profile.dopve = true; NOW = NOW + 5") == ([], ["Kobold Miner"]))
check("NPC kill, both on: announced and logged",
      kill("Creature-0-1-2-3-4-5", "dgks.db.profile.historyPve = true; NOW = NOW + 5") == (["Kobold Miner"], ["Kobold Miner"]))


# ---------- Pet kills count for their owner ----------
def pet_kill(attacker, target, setup_code=""):
    L.execute("RECORDS, TX = {}, {}; NOW = NOW + 5; dgks.db.profile.historyPve = nil; dgks.db.profile.dopve = nil")
    L.execute(setup_code)
    L.execute(f"FIRE('PARTY_KILL', '{attacker}', '{target}')")
    return [r["o"] for r in L.eval("RECORDS").values()], list(L.eval("TX").values())


L.execute("UNITS = { pet = { guid = 'Pet-0-1-2-3-WOLF' } }")
check("our pet's killing blow on a player: announced and logged as our kill",
      pet_kill("Pet-0-1-2-3-WOLF", "Player-2-ZED") == (["Zed"], ["Zed"]), pet_kill("Pet-0-1-2-3-WOLF", "Player-2-ZED"))
check("our pet's NPC kill, PvE logging on: logged quietly",
      pet_kill("Pet-0-1-2-3-WOLF", "Creature-0-1-2-3-4-5", "dgks.db.profile.historyPve = true") == (["Kobold Miner"], []))
check("someone else's pet: not our kill", pet_kill("Pet-0-9-9-9-CAT", "Player-2-ZED") == ([], []))
L.execute("UNITS = {}")
check("no pet out: a pet GUID is not ours", pet_kill("Pet-0-1-2-3-WOLF", "Player-2-ZED") == ([], []))
L.execute("UNITS = { pet = { guid = SECRET } }")
check("pet GUID hidden by the game: not matched", pet_kill("Pet-0-1-2-3-WOLF", "Player-2-ZED") == ([], []))
L.execute("UNITS = {}")

# The same death reported twice (PARTY_KILL and UNIT_DIED on classic) is one kill; a later death is another
L.execute("RECORDS, TX = {}, {}; NOW = NOW + 5")
L.execute("FIRE('PARTY_KILL', 'Player-1-ME', 'Player-2-ZED'); NOW = NOW + 0.01; FIRE('PARTY_KILL', 'Player-1-ME', 'Player-2-ZED')")
recs = lambda: [r["o"] for r in L.eval("RECORDS").values()]
check("same victim twice within 2 seconds: one kill", recs() == ["Zed"], recs())
L.execute("NOW = NOW + 30; FIRE('PARTY_KILL', 'Player-1-ME', 'Player-2-ZED')")
check("same victim again later: a second kill", recs() == ["Zed", "Zed"], recs())

# A kill with no victim GUID (battleground kills, found from our target) is matched by name
L.execute("RECORDS, TX = {}, {}; NOW = NOW + 30")
L.execute("dgks:KillshotTX('Zed', NOW, nil); NOW = NOW + 0.5; dgks:KillshotTX('Zed', NOW, nil)")
check("no GUID: same name twice within 2 seconds: one kill", recs() == ["Zed"], recs())
L.execute("NOW = NOW + 0.5; dgks:KillshotTX('Ann', NOW, nil)")
check("no GUID: a different name right after is its own kill", recs() == ["Zed", "Ann"], recs())
L.execute("NOW = NOW + 30; dgks:KillshotTX('Zed', NOW, nil)")
check("no GUID: same name again later: a second kill", recs() == ["Zed", "Ann", "Zed"], recs())
# A GUID the game hides is not keyed by name (a dungeon pack of same-named mobs can die together)
L.execute("RECORDS, TX = {}, {}; NOW = NOW + 30; dgks.db.profile.historyPve = true")
L.execute("dgks:KillshotTX('Kobold Miner', NOW, SECRET); NOW = NOW + 0.5; dgks:KillshotTX('Kobold Miner', NOW, SECRET)")
check("hidden GUID: same name twice within 2 seconds: both kept", recs() == ["Kobold Miner", "Kobold Miner"], recs())
L.execute("dgks.db.profile.historyPve = nil")

# ---------- Classic: the combat log says whether the killer was player-controlled ----------
C = lua51.LuaRuntime(unpack_returned_tuples=True)
classic_src = death_src.replace("WOW_PROJECT_ID = 1\n", "WOW_PROJECT_ID = 2\n")
ns = {"lua51": lua51, "src": src}
exec(classic_src, ns)
C = ns["make"]()
setup(C)
C.execute(r'''
COMBATLOG_OBJECT_TYPE_PLAYER = 0x400
COMBATLOG_OBJECT_CONTROL_PLAYER = 0x100
COMBATLOG_OBJECT_AFFILIATION_MINE = 0x1
bit = { band = function(a, b) local r, p = 0, 1 while a > 0 and b > 0 do if a % 2 == 1 and b % 2 == 1 then r = r + p end a, b, p = math.floor(a / 2), math.floor(b / 2), p * 2 end return r end }
dgks.TrackDamageTaken = function() end
UnitName = function() return "Me", nil end
UnitGUID = function(u) if u == "player" then return "Player-1-ME" end end
dgks:OnEnable()
''')
classic = C.eval("dgks.CombatLogEventHandler") is not None


def classic_death(src_name, src_flags, setup_code=""):
    C.execute("RECORDS = {}")
    C.execute(setup_code)
    C.execute(f"dgks:CombatLogEventHandler(nil, 1, 'SWING_DAMAGE', false, 'X', '{src_name}', {src_flags}, 0, 'Player-1-ME', 'Me', 0x511, 0, 100)")
    C.execute("dgks:CombatLogEventHandler(nil, 2, 'UNIT_DIED', false, '', nil, 0, 0, 'Player-1-ME', 'Me', 0x511, 0)")
    return [r["o"] for r in C.eval("RECORDS").values()]


check("Classic: killed by a player: logged", classic_death("Zed", 0x548) == ["Zed"], classic_death("Zed", 0x548))
check("Classic: killed by a player's pet: logged", classic_death("Wolf", 0x1148) == ["Wolf"])
check("Classic: killed by an NPC: not logged", classic_death("Kobold Miner", 0xa48) == [])
check("Classic: killed by an NPC, PvE logging on: logged", classic_death("Kobold Miner", 0xa48, "dgks.db.profile.historyPve = true") == ["Kobold Miner"])


# Classic kills by our pet: the combat log marks it as ours (affiliation "mine", 0x1). PARTY_KILL and
# the pet-credited UNIT_DIED both report the death; it must count once.
def classic_pet_kill(src_guid, src_flags, with_damage=True, setup_code=""):
    C.execute("RECORDS = {}; NOW = (NOW or 0) + 30; dgks.db.profile.historyPve = nil; dgks.db.profile.dopve = nil")
    C.execute(setup_code)
    if with_damage:
        C.execute(f"dgks:CombatLogEventHandler(nil, 1, 'SWING_DAMAGE', false, '{src_guid}', 'Wolf', {src_flags}, 0, 'Player-2-ZED', 'Zed', 0x548, 0, 100)")
    C.execute(f"dgks:CombatLogEventHandler(nil, 1.001, 'PARTY_KILL', false, '{src_guid}', 'Wolf', {src_flags}, 0, 'Player-2-ZED', 'Zed', 0x548, 0)")
    C.execute("dgks:CombatLogEventHandler(nil, 1.004, 'UNIT_DIED', false, '', nil, 0, 0, 'Player-2-ZED', 'Zed', 0x548, 0)")
    return [r["o"] for r in C.eval("RECORDS").values()]


C.execute("function dgks:ProcessKillshot() end function dgks:SendCM() end function dgks:Serialize() return 'x' end dgks.db.profile.kstextM = { 'a', 'b', 'c' }")
r = classic_pet_kill("Pet-0-1-WOLF", 0x1111)
check("Classic: our pet's kill reported by PARTY_KILL and UNIT_DIED: one kill", r == ["Zed"], r)
r = classic_pet_kill("Pet-0-1-WOLF", 0x1111, with_damage=False)
check("Classic: our pet's PARTY_KILL alone counts", r == ["Zed"], r)
r = classic_pet_kill("Pet-0-9-CAT", 0x1114)  # their pet also dealt the last damage
check("Classic: an outsider's pet: not our kill", r == [], r)
print("FAILS:", fails)
sys.exit(1 if fails else 0)
