#!/usr/bin/env python3
"""
Daily Reflection Tree — CLI Agent
DT Fellowship Assignment: Part B

Loads reflection-tree.json and walks it deterministically.
No LLM calls. No randomness. Same answers = same path. Always.

Usage:
    python cli.py
    python cli.py --tree path/to/reflection-tree.json
"""

import json
import sys
import os
import re
import time
import argparse
from typing import Optional

# ─────────────────────────────────────────────────────────────
# GUARDRAILS: Validate tree on load — catch broken links early
# ─────────────────────────────────────────────────────────────

def validate_tree(nodes: dict) -> list[str]:
    """
    Run structural validation before any session begins.
    Returns list of errors. Empty list = tree is valid.
    """
    errors = []
    all_ids = set(nodes.keys())

    required_types = {"start", "question", "decision", "reflection", "bridge", "summary", "end"}
    found_types = {n["type"] for n in nodes.values()}

    for required in required_types:
        if required not in found_types:
            errors.append(f"Missing required node type: '{required}'")

    for node_id, node in nodes.items():
        # Check 'next' references exist
        if "next" in node and node["next"] is not None:
            if node["next"] not in all_ids:
                errors.append(f"Node '{node_id}' has broken 'next' reference: '{node['next']}'")

        # Check decision rules reference valid nodes
        if node["type"] == "decision":
            if "rules" not in node:
                errors.append(f"Decision node '{node_id}' has no 'rules'")
            else:
                for rule in node["rules"]:
                    if "next" in rule and rule["next"] not in all_ids:
                        errors.append(f"Decision node '{node_id}' rule points to missing node: '{rule['next']}'")

        # Check question nodes have options
        if node["type"] == "question":
            if "options" not in node or len(node["options"]) < 2:
                errors.append(f"Question node '{node_id}' has fewer than 2 options")
            if "next" not in node:
                errors.append(f"Question node '{node_id}' missing 'next'")

    return errors


# ─────────────────────────────────────────────────────────────
# STATE: Tracks answers and axis signal tallies
# ─────────────────────────────────────────────────────────────

class SessionState:
    def __init__(self):
        self.answers = {}       # { node_id: option_id }
        self.answer_texts = {}  # { node_id: option_text }
        self.axis1 = {"internal": 0, "external": 0, "transitional": 0}
        self.axis2 = {"contribution": 0, "entitlement": 0}
        self.axis3 = {"altrocentric": 0, "selfcentric": 0, "transitional": 0}
        self.path = []          # ordered list of visited node IDs

    def record_answer(self, node_id: str, option_id: str, option_text: str, signal: Optional[str]):
        self.answers[node_id] = option_id
        self.answer_texts[node_id] = option_text
        self.path.append(node_id)
        if signal:
            self._tally(signal)

    def _tally(self, signal: str):
        """Parse 'axis1:internal' → increment state.axis1['internal']"""
        parts = signal.split(":")
        if len(parts) != 2:
            return
        axis, pole = parts[0], parts[1]
        if axis == "axis1" and pole in self.axis1:
            self.axis1[pole] += 1
        elif axis == "axis2" and pole in self.axis2:
            self.axis2[pole] += 1
        elif axis == "axis3" and pole in self.axis3:
            self.axis3[pole] += 1

    def interpolate(self, text: str) -> str:
        """
        Replace {NODE_ID.answer} with the actual answer text recorded.
        Supports fallback syntax: {NODE_A.answer||NODE_B.answer}
        """
        def replacer(match):
            ref = match.group(1)
            # Handle fallback: {A1_Q3_HIGH.answer||A1_Q3_LOW.answer}
            if '||' in ref:
                for part in ref.split('||'):
                    part = part.strip()
                    if '.' in part:
                        node_id, field = part.rsplit('.', 1)
                        if field == 'answer' and node_id in self.answer_texts:
                            return self.answer_texts[node_id]
                return match.group(0)
            if "." in ref:
                node_id, field = ref.rsplit(".", 1)
                if field == "answer" and node_id in self.answer_texts:
                    return self.answer_texts[node_id]
            return match.group(0)  # leave unreplaced if not found

        return re.sub(r"\{([^}]+)\}", replacer, text)


# ─────────────────────────────────────────────────────────────
# DECISION ENGINE: Evaluates rules against state
# ─────────────────────────────────────────────────────────────

def evaluate_decision(node: dict, state: SessionState) -> str:
    """
    Pure deterministic routing. Evaluates rules in order.
    Returns next node ID.
    No LLM. No randomness. Just conditionals.
    """
    for rule in node["rules"]:
        condition = rule.get("condition", "default")

        if condition == "default":
            return rule["next"]

        # Pattern: "A1_OPEN.answer == A"
        answer_match = re.match(r"(\w+)\.answer\s*==\s*(\w+)", condition)
        if answer_match:
            node_id, expected = answer_match.group(1), answer_match.group(2)
            if state.answers.get(node_id) == expected:
                return rule["next"]
            continue

        # Pattern: "axis1.internal >= 2"
        tally_match = re.match(r"(axis\d+)\.(\w+)\s*>=\s*(\d+)", condition)
        if tally_match:
            axis_name, pole, threshold = tally_match.group(1), tally_match.group(2), int(tally_match.group(3))
            axis_state = getattr(state, axis_name, {})
            if axis_state.get(pole, 0) >= threshold:
                return rule["next"]
            continue

    # Safety fallback — should never reach here with valid tree
    raise ValueError(f"Decision node '{node['id']}' — no rule matched. Check tree integrity.")


# ─────────────────────────────────────────────────────────────
# DISPLAY: Terminal rendering
# ─────────────────────────────────────────────────────────────

RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"
CYAN   = "\033[96m"
YELLOW = "\033[93m"
GREEN  = "\033[92m"
PURPLE = "\033[95m"
WHITE  = "\033[97m"
GRAY   = "\033[37m"

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def divider(char="─", width=56):
    print(f"{DIM}{char * width}{RESET}")

def print_slow(text: str, delay: float = 0.018):
    """Print text character by character for a calm, human feel."""
    for char in text:
        print(char, end="", flush=True)
        if char not in (" ", "\n"):
            time.sleep(delay)
    print()

def render_node_header(node_type: str, axis: Optional[int] = None):
    axis_labels = {1: "AGENCY", 2: "GIVING", 3: "FRAME"}
    axis_colors = {1: CYAN, 2: YELLOW, 3: GREEN}

    if axis and axis in axis_labels:
        color = axis_colors[axis]
        label = f"AXIS {axis} — {axis_labels[axis]}"
        print(f"\n{color}{DIM}{label}{RESET}")
    divider()


# ─────────────────────────────────────────────────────────────
# TREE WALKER: Traverses nodes sequentially
# ─────────────────────────────────────────────────────────────

def walk_tree(nodes: dict, state: SessionState):
    current_id = "START"

    while current_id is not None:
        node = nodes.get(current_id)
        if not node:
            print(f"\n{YELLOW}⚠ Node '{current_id}' not found. Session ended.{RESET}")
            break

        node_type = node["type"]
        state.path.append(current_id)

        # ── START ────────────────────────────────────────────
        if node_type == "start":
            clear()
            print(f"\n{PURPLE}{BOLD}{'─'*56}{RESET}")
            print(f"{PURPLE}{BOLD}  🌙  DAILY REFLECTION{RESET}")
            print(f"{PURPLE}{BOLD}{'─'*56}{RESET}\n")
            print_slow(state.interpolate(node["text"]))
            print()
            input(f"{DIM}  Press Enter to begin...{RESET}")
            current_id = node["next"]

        # ── QUESTION ─────────────────────────────────────────
        elif node_type == "question":
            clear()
            render_node_header(node_type, node.get("axis"))
            print()
            print_slow(f"{WHITE}{BOLD}{state.interpolate(node['text'])}{RESET}")
            print()

            options = node["options"]
            for i, opt in enumerate(options):
                label = chr(65 + i)  # A, B, C, D
                print(f"  {CYAN}{label}{RESET}  {opt['text']}")

            print()
            divider("·")

            while True:
                raw = input(f"\n{DIM}  Your answer (A–{chr(64 + len(options))}): {RESET}").strip().upper()
                if raw in [chr(65 + i) for i in range(len(options))]:
                    chosen = next(o for o in options if chr(65 + options.index(o)) == raw)
                    state.record_answer(
                        current_id,
                        raw,
                        chosen["text"],
                        chosen.get("signal")
                    )
                    current_id = node["next"]
                    break
                else:
                    print(f"  {YELLOW}Please enter one of: {', '.join(chr(65+i) for i in range(len(options)))}{RESET}")

        # ── DECISION ─────────────────────────────────────────
        elif node_type == "decision":
            # Invisible to user — just routes
            current_id = evaluate_decision(node, state)

        # ── REFLECTION ───────────────────────────────────────
        elif node_type == "reflection":
            clear()
            render_node_header(node_type, node.get("axis"))
            print()
            text = state.interpolate(node["text"])
            for line in text.split("\n"):
                print_slow(f"  {YELLOW}{line}{RESET}", delay=0.012)
            print()
            input(f"{DIM}  Press Enter to continue...{RESET}")
            current_id = node["next"]

        # ── BRIDGE ───────────────────────────────────────────
        elif node_type == "bridge":
            clear()
            divider("═")
            print()
            text = state.interpolate(node["text"])
            for line in text.split("\n"):
                print_slow(f"  {GREEN}{line}{RESET}", delay=0.014)
            print()
            time.sleep(1.2)
            input(f"{DIM}  Press Enter to continue...{RESET}")
            current_id = node["next"]

        # ── SUMMARY ──────────────────────────────────────────
        elif node_type == "summary":
            clear()
            print(f"\n{PURPLE}{BOLD}{'═'*56}{RESET}")
            print(f"{PURPLE}{BOLD}  YOUR REFLECTION{RESET}")
            print(f"{PURPLE}{BOLD}{'═'*56}{RESET}\n")
            text = state.interpolate(node["text"])
            for line in text.split("\n"):
                print_slow(f"  {WHITE}{line}{RESET}", delay=0.010)
                if line.strip():
                    time.sleep(0.3)
            print()
            input(f"{DIM}  Press Enter to finish...{RESET}")
            current_id = node["next"]

        # ── END ──────────────────────────────────────────────
        elif node_type == "end":
            clear()
            print(f"\n{DIM}{'─'*56}{RESET}\n")
            print_slow(f"  {GRAY}{node['text']}{RESET}", delay=0.05)
            print(f"\n{DIM}{'─'*56}{RESET}\n")
            current_id = None

        else:
            print(f"\n{YELLOW}⚠ Unknown node type '{node_type}' at '{current_id}'. Skipping.{RESET}")
            current_id = node.get("next")


# ─────────────────────────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Daily Reflection Tree — CLI Agent")
    parser.add_argument(
        "--tree",
        default=os.path.join(os.path.dirname(__file__), "..", "tree", "reflection-tree.json"),
        help="Path to reflection-tree.json"
    )
    args = parser.parse_args()

    # Load tree
    try:
        with open(args.tree, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        print(f"\n❌ Tree file not found: {args.tree}")
        print("   Run from project root or pass --tree path/to/reflection-tree.json\n")
        sys.exit(1)
    except json.JSONDecodeError as e:
        print(f"\n❌ Invalid JSON in tree file: {e}\n")
        sys.exit(1)

    nodes = data.get("nodes", {})

    # Guardrail: validate before session
    errors = validate_tree(nodes)
    if errors:
        print("\n❌ Tree validation failed. Fix these errors before running:\n")
        for err in errors:
            print(f"   • {err}")
        print()
        sys.exit(1)

    # Run session
    state = SessionState()
    try:
        walk_tree(nodes, state)
    except KeyboardInterrupt:
        print(f"\n\n{DIM}  Session interrupted. See you tomorrow.{RESET}\n")
        sys.exit(0)


if __name__ == "__main__":
    main()