from loadplanner.models import Box, ContainerType, LoadedContainer, Placement

SMALL = ContainerType("T", "test box", 100, 100, 100, 1000, 100)
TINY = ContainerType("S", "small test box", 50, 50, 50, 1000, 40)


def box(bid="b", l=10, w=10, h=10, kg=1.0, rot="any", fragile=False, msl=float("inf"), stop=1, sku=None):
    return Box(bid, sku or bid, l, w, h, kg, rot, fragile, msl, stop)


def cont(placements, ctype=SMALL):
    for i, p in enumerate(placements, 1):
        if p.step == 0:
            p.step = i
    return LoadedContainer(1, ctype, placements)


def pl(b, x, y, z, l=None, w=None, h=None, step=0):
    return Placement(b, x, y, z, l or b.length, w or b.width, h or b.height, step)
