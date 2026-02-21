from typing import Tuple
def compute_pi_from_product(P=None, I=None, ratio=None) -> Tuple[float,float]:
    """
    Compute P and I gains given a PI ratio defined as:
        ratio = P * I

    Provide exactly one of P or I.

    Parameters
    ----------
    P : float or None
        Proportional gain.
    I : float or None
        Integral gain.
    ratio : float
        Desired PI product ratio (P * I).

    Returns
    -------
    (P, I) : tuple of floats
    """

    if ratio is None:
        raise ValueError("ratio must be provided")

    if (P is None) == (I is None):
        raise ValueError("Provide exactly one of P or I")

    if P is None:
        P = ratio / I
    else:
        I = ratio / P

    return float(P), float(I)

