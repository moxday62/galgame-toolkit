# -*- coding: utf-8 -*-
"""Blender 适配层：把内核产出的 numpy 数组变成可见的场景。

这一层依赖 bpy，只在 Blender 进程内可用。内核本身不碰这里的任何东西。
"""
