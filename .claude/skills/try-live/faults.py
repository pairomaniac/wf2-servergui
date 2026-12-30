"""faults.py: a port in use, a killed server and one that hangs, and what the window says."""

import os
import signal
import socket

from lab import Lab


def check(name, good, text=""):
    print("ok  " if good else "FAIL", name, text)


def server(lab):
    """Not the first process: processes() lists all of Wine, and Proton's own script."""
    return next(pid for pid, words in lab.processes() if words[0].endswith("Wreckfest2.exe"))


with Lab(port=30389) as lab:
    window, runner = lab.window, lab.window.runner
    reported, crashed = window.notices.reported, window.notices.crashed

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as taken:
        taken.bind(("0.0.0.0", lab.port))
        window.bar.start_button.click()
        lab.until(lambda: "Another program uses" in reported.text, 45)
        check("a port in use is explained", not reported.isHidden(), reported.text)
        lab.until(lambda: not runner.running and runner.starting_since is None, 20)

    lab.start()
    os.kill(server(lab), signal.SIGKILL)
    lab.until(lambda: not runner.running and not crashed.isHidden(), 20)
    check("a killed server is explained", not crashed.isHidden(), crashed.text)

    lab.start()
    check("it starts again, and the notice goes", crashed.isHidden())
    before = {pid for pid, _ in lab.processes()}
    os.kill(server(lab), signal.SIGSTOP)
    window.log.line.setText("status")
    window.log.button.click()
    lab.wait(25)  # longer than run_helper() waits
    left = [words[-1] for pid, words in lab.processes() if pid not in before]
    check("a server that hangs leaves no helper behind", not left, left)
    os.kill(server(lab), signal.SIGCONT)
    lab.wait(2)
    check("it answers again", bool(lab.say("version")))
    lab.stop()
