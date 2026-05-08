"""Cython 编译配置 —— 为文本编辑器等性能敏感模块加速"""
from setuptools import setup, Extension
from Cython.Build import cythonize
import numpy as np

extensions = [
    Extension(
        "src.plugins.text_editor.editor_backend",
        ["src/plugins/text_editor/editor_backend.pyx"],
    ),
]

setup(
    name="super_tools_backend",
    ext_modules=cythonize(
        extensions,
        compiler_directives={
            "language_level": "3",
            "boundscheck": False,
            "wraparound": False,
        },
    ),
    include_dirs=[np.get_include()],
)
