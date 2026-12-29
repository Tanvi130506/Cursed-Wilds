"""Cursed Wilds: a jungle survival board game.  Run:  streamlit run cursed_wilds.py"""
import base64
import heapq
import random
from collections import deque

import streamlit as st

GOAL, COLS = 29, 6
CHECKPOINTS = {0, 10, 20}
# Each level has its own hazards, shortcuts and enemy difficulty.
LEVELS = {
    1: dict(name="Jungle Trail", wait=5, speed=1, flood_delay=4,
            escape=3, shortcuts={4: 10, 14: 21},
            hazards={3:"quicksand", 6:"snake", 8:"riddle", 12:"quicksand",
                     15:"flood", 17:"snake", 23:"quicksand", 26:"snake"}),
    2: dict(name="Cursed Ruins", wait=3, speed=2, flood_delay=3,
            escape=4, shortcuts={4: 10, 14: 21},
            hazards={3:"quicksand", 5:"flood", 6:"snake", 8:"riddle",
                     12:"quicksand", 15:"flood", 17:"snake", 19:"riddle",
                     22:"flood", 23:"quicksand", 25:"riddle", 26:"snake"}),
    3: dict(name="Temple of Doom", wait=2, speed=3, flood_delay=2,
            escape=5, shortcuts={4: 10, 14: 21},
            hazards={2:"snake", 3:"quicksand", 5:"flood", 6:"snake",
                     8:"riddle", 9:"flood", 11:"snake", 12:"quicksand",
                     13:"riddle", 15:"flood", 16:"quicksand", 17:"snake",
                     19:"riddle", 21:"snake", 22:"flood", 23:"quicksand",
                     24:"flood", 25:"riddle", 26:"snake", 28:"quicksand"})
}

ICONS = {"quicksand": "🕳️", "snake": "🐍", "riddle": "🗿", "flood": "🌊"}

def configure_level(level):
    global CONFIG, SPECIAL, SHORTCUTS, GRAPH
    CONFIG = LEVELS[level]
    SPECIAL = CONFIG["hazards"]
    SHORTCUTS = CONFIG["shortcuts"]
    GRAPH = {i: [i + 1] if i < GOAL else [] for i in range(GOAL + 1)}
    for a, b in SHORTCUTS.items():
        GRAPH[a].append(b)


def reachable(start, steps):
    """All tiles you can end on after exactly `steps` moves."""
    frontier = {start}
    for _ in range(steps):
        frontier = {n for t in frontier for n in (GRAPH[t] or [t])}
    return sorted(frontier)


def bfs_path(start, target):
    """Shortest path on the undirected map, used by the stampede."""
    queue, seen = deque([[start]]), {start}
    while queue:
        path = queue.popleft()
        node = path[-1]
        if node == target:
            return path
        back = [k for k, v in GRAPH.items() if node in v]
        for nxt in GRAPH[node] + back:
            if nxt not in seen:
                seen.add(nxt)
                queue.append(path + [nxt])
    return [start]


def new_game(level=1):
    st.session_state.g = dict(level=level, 
        pos=0, lives=3, checkpoint=0, shield=0, turn=1, state="ROLL",
        dice=None, beast=None, beast_wait=LEVELS[level]["wait"], floods=[], tries=0, riddle=None,
        log=["The board wakes up. Reach the temple 🏛️"])


def say(msg):
    g["log"].insert(0, f"Turn {g['turn']}: {msg}")


def lose_life(reason):
    if g["shield"]:
        say(f"🛡️ Your shield blocked the danger: {reason}")
        g["state"] = "ROLL"
        g["tries"] = 0
        return
    g["lives"] -= 1
    say(f"💔 {reason} You lost a life.")
    if g["lives"] == 0:
        g["state"] = "DEAD"
        return
    g.update(pos=g["checkpoint"], shield=2, beast=None, beast_wait=CONFIG["wait"],
             floods=[], state="ROLL", tries=0)


def end_turn():
    if g["state"] == "DEAD":
        return
    # Delayed floods: priority queue ordered by the turn they arrive
    while g["floods"] and g["floods"][0][0] <= g["turn"]:
        _, line = heapq.heappop(g["floods"])
        if g["pos"] <= line and g["pos"] not in CHECKPOINTS:
            lose_life("The flood swept you away!")
        else:
            say("🌊 The flood came, but you were safe.")
        if g["state"] == "DEAD":
            return
    # Stampede: follows you along the shortest path
    if g["beast"] is None:
        g["beast_wait"] -= 1
        if g["beast_wait"] <= 0:
            g["beast"] = 0
            say("🦏 A stampede has started behind you!")
    else:
        path = bfs_path(g["beast"], g["pos"])
        g["beast"] = path[min(CONFIG["speed"], len(path) - 1)]
        if g["beast"] == g["pos"]:
            lose_life("The stampede trampled you!")
    g["shield"] = max(0, g["shield"] - 1)
    g["turn"] += 1


def land(tile):
    g.update(pos=tile, dice=None, state="ROLL")
    say(f"You moved to tile {tile}.")
    if tile in CHECKPOINTS:
        g["checkpoint"] = tile
        say("🚩 Checkpoint saved.")
    if tile == GOAL:
        g["state"] = "WON"
        return
    kind = SPECIAL.get(tile)
    if kind == "snake":
        lose_life("A snake bit you!")
    elif kind == "quicksand":
        g.update(state="TRAPPED", tries=3)
        say(f"🕳️ Quicksand! Roll {CONFIG['escape']} or more to escape.")
    elif kind == "riddle":
        a, b = random.randint(6, 15), random.randint(3, 9)
        answer = a * b
        options = random.sample([answer, answer + a, answer - b, answer + 2], 4)
        g.update(state="RIDDLE", riddle=(f"What is {a} × {b}?", options, answer))
    elif kind == "flood":
        heapq.heappush(g["floods"], (g["turn"] + CONFIG["flood_delay"], min(tile + 5, GOAL - 1)))
        say(f"🌊 A flood is coming in {CONFIG['flood_delay']} turns. Get past tile {min(tile + 5, GOAL - 1)}!")
    if g["state"] == "ROLL":  # trap and riddle turns end after they are resolved
        end_turn()


def xy(i):
    row, col = divmod(i, COLS)
    if row % 2:
        col = COLS - 1 - col                      # snake-shaped path
    return 60 + col * 110, 440 - row * 100


def board():
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 670 500">',
           '<rect width="670" height="500" rx="18" fill="#123524"/>']
    for a, nexts in GRAPH.items():
        for b in nexts:
            (x1, y1), (x2, y2) = xy(a), xy(b)
            style = 'stroke="#ffb703" stroke-dasharray="10 7"' if b != a + 1 else 'stroke="#c9a66b"'
            svg.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" {style} stroke-width="7"/>')
    for i in range(GOAL + 1):
        x, y = xy(i)
        fill = "#8ecae6" if i in CHECKPOINTS else "#f4e3b2"
        icon = "🏛️" if i == GOAL else "🚩" if i in CHECKPOINTS else ICONS.get(SPECIAL.get(i), "")
        svg.append(f'<rect x="{x-38}" y="{y-35}" width="76" height="70" rx="12" fill="{fill}"/>'
                   f'<text x="{x-31}" y="{y-19}" font-size="14" fill="#333">{i}</text>'
                   f'<text x="{x}" y="{y+10}" font-size="28" text-anchor="middle">{icon}</text>')
    for tile, icon, dx, color in ((g["beast"], "🦏", -20, "#d62828"), (g["pos"], "🧍", 20, "#6a4c93")):
        if tile is not None:
            x, y = xy(tile)
            svg.append(f'<circle cx="{x+dx}" cy="{y+16}" r="21" fill="white" stroke="{color}" stroke-width="5"/>'
                       f'<text x="{x+dx}" y="{y+25}" font-size="26" text-anchor="middle">{icon}</text>')
    data = base64.b64encode("".join(svg + ["</svg>"]).encode()).decode()
    st.markdown(f'<img src="data:image/svg+xml;base64,{data}" width="100%">', unsafe_allow_html=True)


st.set_page_config(page_title="Cursed Wilds", page_icon="🌴", layout="wide")
if "g" not in st.session_state:
    new_game()
g = st.session_state.g
configure_level(g["level"])

st.title("🌴 Cursed Wilds")
level = g["level"]
st.subheader(f"Level {level}/3 — {CONFIG['name']}")
st.progress((level - 1 + g["pos"] / GOAL) / 3)
st.caption("Reach the temple to unlock the next level. Each new level has more hurdles and a faster stampede.")
left, right = st.columns([2, 1])

with right:
    a, b, c = st.columns(3)
    a.metric("Lives", "❤️" * g["lives"] or "💀")
    b.metric("Tile", f"{g['pos']}/{GOAL}")
    c.metric("Turn", g["turn"])
    if g["shield"]:
        st.info("🛡️ Shield active")
    for due, line in sorted(g["floods"]):
        st.warning(f"🌊 Flood in {due - g['turn'] + 1} turn(s). Get past tile {line}.")

    if g["state"] == "DEAD":
        st.error("💀 YOU DIED. All three lives are gone.")
    elif g["state"] == "WON":
        if level < len(LEVELS):
            st.success(f"🏆 Level {level} completed!")
            if st.button("➡️ Start next level", use_container_width=True):
                new_game(level + 1)
                st.rerun()
        else:
            st.success("🏆 All levels completed! You broke the curse!")
            st.balloons()
    elif g["state"] == "ROLL":
        if st.button("🎲 Roll the dice", use_container_width=True):
            g.update(dice=random.randint(1, 6), state="MOVE")
            st.rerun()
    elif g["state"] == "MOVE":
        st.subheader(f"🎲 You rolled {g['dice']}")
        for t in reachable(g["pos"], g["dice"]):
            label = f"Move to tile {t} {ICONS.get(SPECIAL.get(t), '')}"
            if st.button(label, key=f"m{t}", use_container_width=True):
                land(t)
                st.rerun()
    elif g["state"] == "TRAPPED":
        st.warning(f"🕳️ Stuck in quicksand. {g['tries']} tries left.")
        if st.button(f"🎲 Roll to escape (need {CONFIG['escape']}+)", use_container_width=True):
            roll = random.randint(1, 6)
            g["tries"] -= 1
            if roll >= CONFIG["escape"]:
                say(f"You rolled {roll} and escaped!")
                g["state"] = "ROLL"
            else:
                say(f"You rolled {roll}. Still stuck.")
                if g["tries"] == 0:
                    lose_life("You sank in the quicksand!")
            end_turn()
            st.rerun()
    elif g["state"] == "RIDDLE":
        question, options, answer = g["riddle"]
        st.info(f"🗿 The stone idol asks: {question}")
        for n in options:
            if st.button(str(n), key=f"r{n}", use_container_width=True):
                g["state"] = "ROLL"
                if n == answer:
                    say("🗿 Correct! The idol lets you pass.")
                else:
                    lose_life("Wrong answer!")
                end_turn()
                st.rerun()

    if st.button("Restart level"):
        new_game(level)
        st.rerun()
    if level > 1 and st.button("Restart from level 1"):
        new_game(1)
        st.rerun()

with left:
    board()
    st.caption("🕳️ quicksand  🐍 snake  🗿 riddle  🌊 flood  🚩 checkpoint  "
               "🦏 stampede  🧍 you. Dashed orange lines are shortcuts.")

with right:
    st.subheader("Story so far")
    for line in g["log"][:6]:
        st.write(line)
