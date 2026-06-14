"""Definizione dei vincoli geometrici 2D.

I tipi sono stringhe stabili: vengono salvate così nei PropertyGroup,
quindi cambiarle richiederebbe una migrazione dello schema.
"""

from dataclasses import dataclass

COINCIDENT = 'COINCIDENT'
HORIZONTAL = 'HORIZONTAL'
VERTICAL = 'VERTICAL'
DISTANCE = 'DISTANCE'
PARALLEL = 'PARALLEL'
PERPENDICULAR = 'PERPENDICULAR'
EQUAL_LENGTH = 'EQUAL_LENGTH'
ANGLE = 'ANGLE'
RADIUS = 'RADIUS'
MIDPOINT = 'MIDPOINT'
POINT_ON_LINE = 'POINT_ON_LINE'
POINT_ON_CIRCLE = 'POINT_ON_CIRCLE'
TANGENT = 'TANGENT'
FIXED = 'FIXED'
SYMMETRIC = 'SYMMETRIC'

# Classificazione per arità/entità riferite: guida validazione, solver e UI.
POINT_POINT_TYPES = frozenset({COINCIDENT})          # a, b = punti
LINE_TYPES = frozenset({HORIZONTAL, VERTICAL, DISTANCE})  # a = linea
LINE_LINE_TYPES = frozenset({PARALLEL, PERPENDICULAR, EQUAL_LENGTH, ANGLE})  # a, b = linee
CIRCULAR_TYPES = frozenset({RADIUS})                 # a = cerchio o arco
POINT_LINE_TYPES = frozenset({MIDPOINT, POINT_ON_LINE})  # a = punto, b = linea
POINT_CIRCULAR_TYPES = frozenset({POINT_ON_CIRCLE})      # a = punto, b = cerchio/arco
CURVE_LINE_TYPES = frozenset({TANGENT})                  # a = arco/curva, b = linea
POINT_TYPES = frozenset({FIXED})                         # a = punto
SYMMETRIC_TYPES = frozenset({SYMMETRIC})                 # a, b = punti; c = asse (linea)

TYPES = (POINT_POINT_TYPES | LINE_TYPES | LINE_LINE_TYPES | CIRCULAR_TYPES
         | POINT_LINE_TYPES | POINT_CIRCULAR_TYPES | CURVE_LINE_TYPES
         | POINT_TYPES | SYMMETRIC_TYPES)

# vincoli con un valore numerico (quotabili e legabili a un parametro)
VALUED_TYPES = frozenset({DISTANCE, ANGLE, RADIUS})

LABELS = {
    COINCIDENT: "Coincidenti",
    HORIZONTAL: "Orizzontale",
    VERTICAL: "Verticale",
    DISTANCE: "Distanza",
    PARALLEL: "Parallele",
    PERPENDICULAR: "Perpendicolari",
    EQUAL_LENGTH: "Lunghezze uguali",
    ANGLE: "Angolo",
    RADIUS: "Raggio",
    MIDPOINT: "Punto medio",
    POINT_ON_LINE: "Punto su linea",
    POINT_ON_CIRCLE: "Punto su cerchio",
    TANGENT: "Tangente",
    FIXED: "Bloccato",
    SYMMETRIC: "Simmetrici",
}


@dataclass
class Constraint:
    id: int
    type: str
    a: int            # linea (LINE/LINE_LINE) o primo punto (COINCIDENT/SYMMETRIC)
    b: int = 0        # seconda linea (LINE_LINE) o secondo punto (COINCIDENT/SYMMETRIC)
    value: float = 0.0  # lunghezza per DISTANCE/RADIUS, gradi per ANGLE
    offset: float = 0.3  # distanza della linea di quota dall'entità (DISTANCE)
    param: str = ""   # nome del parametro che pilota value ("" = valore fisso)
    c: int = 0        # terzo riferimento: asse (linea) per SYMMETRIC
