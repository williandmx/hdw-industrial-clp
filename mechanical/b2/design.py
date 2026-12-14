"""B2 enclosure dimensions in mm. Coordinates use the PCB top left and +Y down."""

WIDTH, DEPTH = 180, 160
SIDE, END = 14, 16
SEAM, HEIGHT = 23.6, 53.6
FLOOR, ROOF, WALL = 3.2, 3.2, 2.8
BOARD_BOTTOM = 12.0
BOARD_TOP = BOARD_BOTTOM + 1.6
INSERT = 4.1  # As-printed pilot target 4.0. Qualify using the gauges.
HOLES = [(16.5, 3.8), (175, 4.3), (16.5, 155.5), (175, 155.5)]
CORNERS = [(x, y) for x in (-4.5, 184.5) for y in (-6.5, 166.5)]
PANEL = [(x, y) for x in (32, 148) for y in (-7.25, 167.25)]
RAIL = [(x, y) for x in (35, 145) for y in (65.125, 94.875)]
LEFT = [12 + 11.5 * k for k in range(8)] + [110, 131]
POWER = 162.54
JST = [20, 40, 60, 80]
FIELD_SLOT, HARNESS_SLOT = 9.6, 15.6
VENTS = [39 + 6 * k for k in range(18)]
PILOTS = [3.9, 4.0, 4.1, 4.2, 4.3]
