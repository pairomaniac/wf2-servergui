"""Choose each installed Proton in Settings, then start, change track and stop a server with it."""

import sys
from pathlib import Path

from lab import Lab

from wf2_servergui.core.steam import protons

failed = False
for number, (folder, name) in enumerate(protons().items()):
    with Lab(30401 + number) as lab:
        combo = lab.window.settings.proton
        combo.setCurrentIndex(combo.findText(name))
        lab.window.foot.save_button.click()
        lab.proton = Path(folder)  # its wineserver ends what is left
        try:
            lab.start()
            running = [text for _, arguments in lab.processes() for text in arguments]
            used = any(str(folder) in text for text in running)
            before = len(lab.levels)
            lab.say("level track15_1")
            changed = lab.until(lambda n=before: len(lab.levels) > n, 10)
            lab.stop()
            ok = used and changed
            print(f"{name}: {'ok' if ok else f'FAILED, used: {used}, track changed: {changed}'}")
        except RuntimeError as error:
            ok = False
            print(f"{name}: FAILED, {error}")
        failed |= not ok
sys.exit(failed)
