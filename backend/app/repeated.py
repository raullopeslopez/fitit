"""La cantidad que repites: la moda de lo que apuntaste.

Vivía en `routers/foods.py` (`/frequent`); la usan también el diario
(`food_log`) y las alternativas del descubrimiento (#423), así que se mueve
aquí tal cual en lugar de copiarla.
"""


def most_repeated(values):
    """El valor que más se repite; a igualdad, el de la entrada más reciente.

    El desempate no es un detalle: con 80, 80 y 200 g la moda es 80 —la
    cantidad que de verdad usas—, pero con 80 y 200 las dos empatan y lo último
    que hiciste es la mejor apuesta. `values` llega ya de la más nueva a la más
    vieja, así que el primer máximo que encuentra es el más reciente.
    """
    counts: dict[object, int] = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return max(counts, key=lambda value: counts[value])
