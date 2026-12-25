"""Questions for you. They run in a separate process, so they work from any thread.
Texts are passed as arguments, never pasted into the script."""

import subprocess

CONFIRM = """on run a
display dialog (item 1 of a) with title "Echodive" buttons {"No", "Do it"} ¬
  default button "No" giving up after 60
if gave up of result then return "No"
return button returned of result
end run"""
QUESTION = """on run a
set r to display dialog (item 1 of a) with title "Echodive" default answer "" giving up after 80
if gave up of r then error number -128
return text returned of r
end run"""
NOTIFY = """on run a
display notification (item 1 of a) with title "Echodive"
end run"""


def start(question):
    """Show the question and return its process, so it can be closed from elsewhere."""
    script = CONFIRM if question.kind == "confirm" else QUESTION
    return subprocess.Popen(
        ["osascript", "-e", script, question.text], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True
    )


def answer(question, process):
    """Only a click on Do it counts as yes. Enter, silence and errors all mean no."""
    said = process.stdout.read().strip()
    if question.kind == "confirm":
        return process.returncode == 0 and said == "Do it"
    return said if process.returncode == 0 else None


def notify(text):
    subprocess.Popen(["osascript", "-e", NOTIFY, text[:400]])
