"""

Intro to project ...


Setup
=====

In order to use this library, ...


Main concepts
=============

Describe typical classes found in project

.. autoclass:: SampleClassName
   :members:


"""

from .geometry_basics import *
from .algorithms import *
from .material_processes_0 import *
from .material_processes_1_mesh import *
from .material_processes_1_brep import *
from .material_processes_1_volume import *

import importlib

_assignment_02_02 = importlib.import_module(
    ".assignement-02-02",
    __name__,
)
create_connected_truchet = _assignment_02_02.create_connected_truchet
create_joined_face_pattern = _assignment_02_02.create_joined_face_pattern

__all__ = [
    "create_connected_truchet",
    "create_joined_face_pattern",
]
