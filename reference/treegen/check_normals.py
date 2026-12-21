import bpy, numpy as np
for name in ("Tree_Trunk_Branches", "Tree_Twigs", "Grass"):
    me = bpy.data.objects[name].data
    n = len(me.polygons)
    nor = np.zeros(n*3, np.float32); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1,3)
    cen = np.zeros(n*3, np.float32); me.polygons.foreach_get("center", cen); cen = cen.reshape(-1,3)
    area = np.zeros(n, np.float32); me.polygons.foreach_get("area", area)
    vol = float((cen*nor).sum(1).__mul__(area).sum()/3.0)
    print("SIGNED VOL %-20s faces=%7d  vol=%+.4f m3  (positive = normals outward)" % (name, n, vol))
me = bpy.data.objects["Tree_Leaves"].data
n = len(me.polygons)
nor = np.zeros(n*3, np.float32); me.polygons.foreach_get("normal", nor); nor = nor.reshape(-1,3)
print("LEAF faces:", n, " normals up frac: %.3f" % (nor[:,2] > 0).mean())
