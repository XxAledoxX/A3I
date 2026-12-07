-- Pruebas de las restricciones de db/017_actuadores.sql
-- Lanzar con: sudo mariadb --force < tests/sql/pruebas_017.sql
-- Las 7 modificaciones marcadas con "FALLA" tienen que dar error. ROLLBACK al final.

USE a3i;
START TRANSACTION;

SET @camara = (SELECT id_dispositivo FROM dispositivo WHERE nombre = 'camara');

-- Datos válidos: la cámara con bandas, velocidad y una consigna de seguridad1
UPDATE actuador
SET max_normal = 50, max_restringida = 100, velocidad = 100,
    fecha_consigna = NOW(),
    id_usuario_consigna = (SELECT id_usuario FROM usuario WHERE login = 'seguridad1')
WHERE id_dispositivo = @camara;
SELECT 'Válidas insertadas' AS paso,
       (SELECT COUNT(*) FROM actuador WHERE max_normal IS NOT NULL) AS con_bandas;

-- 1. FALLA (ck_actuador_bandas): bandas al revés
UPDATE actuador SET max_normal = 90, max_restringida = 70 WHERE id_dispositivo = @camara;

-- 2. FALLA (ck_actuador_bandas): solo max_normal
UPDATE actuador SET max_normal = 70, max_restringida = NULL WHERE id_dispositivo = @camara;

-- 3. FALLA (ck_actuador_bandas): solo max_restringida
UPDATE actuador SET max_normal = NULL, max_restringida = 90 WHERE id_dispositivo = @camara;

-- 4. FALLA (ck_actuador_bandas): banda por encima de 100
UPDATE actuador SET max_normal = 70, max_restringida = 101 WHERE id_dispositivo = @camara;

-- 5. FALLA (ck_actuador_velocidad): velocidad 0
UPDATE actuador SET velocidad = 0 WHERE id_dispositivo = @camara;

-- 6. FALLA (ck_actuador_velocidad): velocidad 101
UPDATE actuador SET velocidad = 101 WHERE id_dispositivo = @camara;

-- 7. FALLA (fk_actuador_usuario): consigna de un usuario que no existe
UPDATE actuador
SET id_usuario_consigna = (SELECT MAX(id_usuario) + 1 FROM usuario)
WHERE id_dispositivo = @camara;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM actuador WHERE max_normal IS NOT NULL) AS con_bandas;
