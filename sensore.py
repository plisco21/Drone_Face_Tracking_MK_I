import numpy as np
import matplotlib.pyplot as plt

# Simulazione dati di pressione con rumore
np.random.seed(42)
fs = 50  # Frequenza di campionamento: 50 Hz
t = np.linspace(0, 10, fs * 10)
pressione_reale = 1013 + 0.5 * np.sin(2 * np.pi * 0.2 * t)  # Variazione lenta
rumore = np.random.normal(0, 0.6, len(t))
pressione_misurata = pressione_reale + rumore

# Kalman filter 1D
def kalman_filter(z_vals, Q=0.01, R=0.5):
    x = 0
    P = 1
    result = []
    for z in z_vals:
        # Predict
        x_pred = x
        P_pred = P + Q

        # Update
        K = P_pred / (P_pred + R)
        x = x_pred + K * (z - x_pred)
        P = (1 - K) * P_pred

        result.append(x)
    return result

# Media mobile
def moving_average(data, window_size):
    return np.convolve(data, np.ones(window_size)/window_size, mode='same')

# Applichiamo i filtri
kalman_output = kalman_filter(pressione_misurata)
media_mobile_output = moving_average(pressione_misurata, window_size=10)

# Plot
plt.figure(figsize=(14, 6))
plt.plot(t, pressione_misurata, label='Pressione misurata (rumorosa)', alpha=0.4)
plt.plot(t, pressione_reale, label='Pressione reale (simulata)', linewidth=2)
plt.plot(t, media_mobile_output, label='Media mobile', linestyle='--')
plt.plot(t, kalman_output, label='Filtro di Kalman', linestyle='-.', linewidth=2)
plt.legend()
plt.xlabel('Tempo [s]')
plt.ylabel('Pressione [hPa]')
plt.title('Confronto tra pressione reale, rumorosa, media mobile e filtro di Kalman')
plt.grid(True)
plt.tight_layout()
plt.show()
