from functools import lru_cache

import numpy as np
from scipy.linalg import eigh_tridiagonal
from scipy.optimize import least_squares


@lru_cache(maxsize=1)
def radial_grid():
    faces = 1.0 - (1.0 - np.linspace(0.0, 1.0, 161)) ** 2
    centers = (faces[:-1] + faces[1:]) / 2.0
    volumes = np.diff(faces**3) / 3.0
    return faces, centers, volumes


def coupled_modes(a, b):
    faces, centers, volumes = radial_grid()
    conductance = a * faces[1:-1] ** 2 / np.diff(centers)
    surface_conductance = 1.0 / (1.0 / b + (1.0 - centers[-1]) / a)
    diagonal = np.zeros_like(centers)
    diagonal[:-1] += conductance / volumes[:-1]
    diagonal[1:] += conductance / volumes[1:]
    diagonal[-1] += surface_conductance / volumes[-1]
    off_diagonal = -conductance / np.sqrt(volumes[:-1] * volumes[1:])
    rates, vectors = eigh_tridiagonal(diagonal, off_diagonal)
    weights = 3.0 * (np.sqrt(volumes) @ vectors) ** 2
    return rates, weights


def filtered_modes(time, rates, weights, tau):
    gamma = 1.0 / tau
    difference = np.abs(rates - gamma)
    equal = difference < 1e-9 * np.maximum(rates, gamma)
    integral = np.empty((len(time), len(rates)))
    integral[:, equal] = time[:, None]
    integral[:, ~equal] = -np.expm1(-np.outer(time, difference[~equal])) / difference[~equal]
    decay = np.exp(-np.outer(time, np.minimum(rates, gamma)))
    outlet_rate = (decay * integral) @ (weights * rates * gamma)
    material_fraction = -np.expm1(-np.outer(time, rates)) @ weights
    return np.maximum(material_fraction - tau * outlet_rate, 0.0)


def sphere_diffusion_fraction(time, a):
    fourier_number = a * np.maximum(time, 0.0)
    fraction = np.zeros_like(fourier_number)
    early = (fourier_number > 0.0) & (fourier_number < 0.02)
    fraction[early] = 6.0 * np.sqrt(fourier_number[early] / np.pi) - 3.0 * fourier_number[early]
    late = fourier_number >= 0.02
    n = np.arange(1, 41, dtype=float)
    eigenvalues = np.pi**2 * n * n
    fraction[late] = 1.0 - np.exp(-np.outer(fourier_number[late], eigenvalues)) @ (6.0 / eigenvalues)
    return fraction


@lru_cache(maxsize=1)
def quadrature():
    nodes, weights = np.polynomial.legendre.leggauss(64)
    return (nodes + 1.0) / 2.0, weights / 2.0


def filtered_diffusion(time, a, tau):
    nodes, weights = quadrature()
    fraction = np.zeros_like(time)
    early = (time > 0.0) & (time <= 20.0 * tau)
    times = time[early, None]
    sample_times = times * nodes[None, :] ** 2
    sample_fraction = sphere_diffusion_fraction(sample_times.ravel(), a).reshape(sample_times.shape)
    fraction[early] = np.sum(
        2.0 * times / tau * nodes[None, :]
        * np.exp(-times / tau * (1.0 - nodes[None, :] ** 2))
        * sample_fraction * weights[None, :],
        axis=1,
    )
    late = time > 20.0 * tau
    sample_times = time[late, None] - 20.0 * tau * nodes[None, :]
    sample_fraction = sphere_diffusion_fraction(sample_times.ravel(), a).reshape(sample_times.shape)
    fraction[late] = np.sum(
        20.0 * np.exp(-20.0 * nodes)[None, :] * sample_fraction * weights[None, :],
        axis=1,
    )
    return fraction


def outlet_rate(model, bin_start_s, bin_end_s, fixed_capacity, background_rate, a, b, delay, tau):
    times = np.maximum(np.r_[bin_start_s - delay, bin_end_s - delay], 0.0)
    if model == "D":
        fraction = filtered_diffusion(times, a, tau)
    else:
        if model == "S":
            rates, weights = np.array([3.0 * b]), np.array([1.0])
        else:
            rates, weights = coupled_modes(a, b)
        fraction = filtered_modes(times, rates, weights, tau)
    start, end = np.split(fraction, 2)
    duration = bin_end_s - bin_start_s
    predicted = fixed_capacity * (end - start) / duration
    if np.any(background_rate):
        left, right = np.split(times, 2)
        before_arrival = np.maximum(np.minimum(bin_end_s, delay) - bin_start_s, 0.0)
        missing_front = (before_arrival + tau * (np.exp(-left / tau) - np.exp(-right / tau))) / duration
        predicted -= background_rate * missing_front
    return predicted


def fit_model(model, bin_start_s, bin_end_s, measured_rate, fixed_capacity, background_rate):
    if model not in ("S", "D", "SD"):
        raise ValueError("Model must be S, D, or SD.")
    use_a = model in ("D", "SD")
    use_b = model in ("S", "SD")
    parameter_ranges = []
    if use_a:
        parameter_ranges.append((1e-10, 0.2))
    if use_b:
        parameter_ranges.append((1e-10, 0.02))
    parameter_ranges.append((5.0, 30.0))
    limits = np.vstack((np.log(parameter_ranges), [20.0, 70.0]))
    lower, upper = limits.T
    scale = max(np.std(measured_rate), 0.005)

    def decode(parameters):
        rates = np.exp(parameters[:-1])
        a = rates[0] if use_a else None
        b = rates[-2] if use_b else None
        return a, b, parameters[-1], rates[-1]

    def predict(parameters):
        return outlet_rate(
            model, bin_start_s, bin_end_s, fixed_capacity, background_rate, *decode(parameters)
        )

    def residual(parameters):
        return (predict(parameters) - measured_rate) / scale

    initial_values = (
        (5e-7, 2e-5, 20.0, 20.0),
        (2e-5, 2e-4, 40.0, 40.0),
        (2e-3, 3e-6, 10.0, 60.0),
    )
    solutions = []
    for a, b, tau, delay in initial_values:
        physical = []
        if use_a:
            physical.append(a)
        if use_b:
            physical.append(b)
        physical.append(tau)
        initial = np.r_[np.log(physical), delay]
        solution = least_squares(
            residual, np.clip(initial, lower + 1e-7, upper - 1e-7),
            bounds=(lower, upper), max_nfev=180,
            ftol=1e-9, xtol=1e-9, gtol=1e-8, diff_step=1e-4,
        )
        solutions.append(solution)
    best = min(solutions, key=lambda s: s.fun @ s.fun)
    a, b, delay, tau = decode(best.x)
    prediction = predict(best.x)
    errors = measured_rate - prediction
    parameters = {
        "a_s_inv": a,
        "b_s_inv": b,
        "delay_s": delay,
        "tau_response_s": tau,
        "rmse_umol_g_s": np.sqrt((errors @ errors) / len(errors)),
    }
    return parameters, prediction

