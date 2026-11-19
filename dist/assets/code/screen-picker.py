#!/usr/bin/env python3

import curses
import shlex
import subprocess

SCREENS = [
    {
        "label": "1",
        "output": "DP-1",
        "x": 0,
        "y": 0,
    },
    {
        "label": "2",
        "output": "DP-2",
        "x": 2560,
        "y": 1080,
    },
    {
        "label": "3",
        "output": "DP-3",
        "x": 2560,
        "y": 0,
    },
]


def enable_command(output):
    return ["cosmic-randr", "enable", output]


def disable_command(output):
    return ["cosmic-randr", "disable", output]


def position_command(output, x, y):
    # If your cosmic-randr position syntax differs, change only this function.
    return ["cosmic-randr", "position", output, str(x), str(y)]


def command_to_string(command):
    return " ".join(shlex.quote(part) for part in command)


def build_commands(enabled):
    commands = []

    for index, screen in enumerate(SCREENS):
        output = screen["output"]

        if enabled[index]:
            commands.append(enable_command(output))
        else:
            commands.append(disable_command(output))

    for index, screen in enumerate(SCREENS):
        if enabled[index]:
            commands.append(
                position_command(
                    screen["output"],
                    screen["x"],
                    screen["y"],
                )
            )

    return commands


def run_commands(commands):
    for command in commands:
        subprocess.run(command, check=True)


def draw(stdscr, selected_index, enabled, message):
    stdscr.clear()

    stdscr.addstr(0, 0, "COSMIC screen picker")
    stdscr.addstr(1, 0, "Left/Right = move | Space = toggle | Enter = apply | q = quit")
    stdscr.addstr(3, 0, "Selected enabled screens:")

    x = 0
    y = 5

    for index, screen in enumerate(SCREENS):
        label = screen["label"]
        mark = "x" if enabled[index] else " "
        text = f"{label} [{mark}]"

        if index == selected_index:
            stdscr.attron(curses.A_REVERSE)
            stdscr.addstr(y, x, text)
            stdscr.attroff(curses.A_REVERSE)
        else:
            stdscr.addstr(y, x, text)

        x += len(text) + 4

    stdscr.addstr(7, 0, "Generated commands:")

    commands = build_commands(enabled)
    for index, command in enumerate(commands):
        stdscr.addstr(8 + index, 0, command_to_string(command))

    if message:
        stdscr.addstr(10 + len(commands), 0, message)

    stdscr.refresh()


def main(stdscr):
    curses.curs_set(0)
    stdscr.keypad(True)

    selected_index = 0
    enabled = [True, True, True]
    message = ""

    while True:
        draw(stdscr, selected_index, enabled, message)

        key = stdscr.getch()

        if key == curses.KEY_LEFT:
            selected_index = max(0, selected_index - 1)

        elif key == curses.KEY_RIGHT:
            selected_index = min(len(SCREENS) - 1, selected_index + 1)

        elif key == ord(" "):
            if enabled[selected_index] and sum(enabled) == 1:
                message = "Refusing to disable the last enabled screen."
            else:
                enabled[selected_index] = not enabled[selected_index]
                message = ""

        elif key in (curses.KEY_ENTER, 10, 13):
            commands = build_commands(enabled)

            try:
                run_commands(commands)
                message = "Applied."
            except subprocess.CalledProcessError as error:
                message = f"Command failed: {command_to_string(error.cmd)}"

        elif key in (ord("q"), ord("Q")):
            break


if __name__ == "__main__":
    curses.wrapper(main)
