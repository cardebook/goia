#!/usr/bin/env python3
"""Select a software EGL context for the upstream TripoSR texture baker."""
from pathlib import Path
import runpy
import sys

import moderngl

original = moderngl.create_context


def software_egl(*args, **kwargs):
    kwargs['backend'] = 'egl'
    return original(*args, **kwargs)


moderngl.create_context = software_egl
entry = Path(__file__).resolve().parent.parent / 'animation-studio' / 'triposr_entry.py'
sys.argv = [str(entry), *sys.argv[1:]]
runpy.run_path(str(entry), run_name='__main__')
