-- Bandas, velocidad y última consigna de cada actuador (RF-046).
-- Diseño en Assets/Models/vigente/Diseno-actuadores.pdf

SET NAMES utf8mb4;
USE a3i;

-- velocidad en puntos por segundo; bandas NULL = sin bandas; por encima de max_restringida, prohibida
ALTER TABLE actuador
    ADD COLUMN velocidad           TINYINT UNSIGNED NOT NULL DEFAULT 25,
    ADD COLUMN max_normal          TINYINT UNSIGNED NULL,
    ADD COLUMN max_restringida     TINYINT UNSIGNED NULL,
    ADD COLUMN fecha_consigna      DATETIME         NULL,
    ADD COLUMN id_usuario_consigna INT              NULL,
    ADD CONSTRAINT fk_actuador_usuario FOREIGN KEY (id_usuario_consigna)
        REFERENCES usuario (id_usuario)
        ON UPDATE CASCADE ON DELETE RESTRICT,
    ADD CONSTRAINT ck_actuador_bandas CHECK (
        (max_normal IS NULL AND max_restringida IS NULL)
        OR (max_normal IS NOT NULL AND max_restringida IS NOT NULL
            AND max_normal <= max_restringida AND max_restringida <= 100)),
    ADD CONSTRAINT ck_actuador_velocidad CHECK (velocidad BETWEEN 1 AND 100);

UPDATE actuador a
JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.max_normal = 70, a.max_restringida = 90, a.velocidad = 2
WHERE d.nombre = 'turbina';

UPDATE actuador a
JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.max_normal = 80, a.max_restringida = 95, a.velocidad = 5
WHERE d.nombre = 'bomba_agua';

UPDATE actuador a
JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.max_normal = 60, a.max_restringida = 85, a.velocidad = 10
WHERE d.nombre = 'humidificador';

INSERT INTO parametro (nombre, valor) VALUES
    ('espera_consigna_s', 20),
    ('paso_simulador_s', 5);
