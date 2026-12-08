-- Pruebas de actualizar_actuadores en db/018_consignas.sql
-- Lanzar con: sudo mariadb --force < tests/sql/pruebas_018.sql
-- Cuatro llamadas seguidas; en cada SELECT, la columna esperado dice lo que debe salir. ROLLBACK al final.

USE a3i;
START TRANSACTION;

-- Turbina 20 → 60 (velocidad 2 × paso 5 = 10 por llamada)
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 20, a.consigna = 60, a.movimiento = 'en_movimiento' WHERE d.nombre = 'turbina';
-- Bomba bajando 80 → 3 (velocidad 5: 25 por llamada)
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 80, a.consigna = 3, a.movimiento = 'en_movimiento' WHERE d.nombre = 'bomba_agua';
-- Humidificador 0 → 7 (velocidad 10: 50 por llamada, no se pasa)
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 0, a.consigna = 7, a.movimiento = 'en_movimiento' WHERE d.nombre = 'humidificador';
-- Barrera 0 → 100 (velocidad 25: 125 por llamada, llega en la primera sin pasarse)
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 0, a.consigna = 100, a.movimiento = 'en_movimiento' WHERE d.nombre = 'barrera';
-- Cámara quieta: posicion = consigna, no cambia
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 40, a.consigna = 40, a.movimiento = 'inmovil' WHERE d.nombre = 'camara';

CALL actualizar_actuadores();
SELECT 'Llamada 1' AS paso, d.nombre, a.posicion, a.movimiento,
       CASE d.nombre WHEN 'turbina' THEN '30 en_movimiento' WHEN 'bomba_agua' THEN '55 en_movimiento'
                     WHEN 'humidificador' THEN '7 inmovil' WHEN 'barrera' THEN '100 inmovil'
                     ELSE '40 inmovil' END AS esperado
FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
ORDER BY d.id_dispositivo;

CALL actualizar_actuadores();
SELECT 'Llamada 2' AS paso, d.nombre, a.posicion, a.movimiento,
       CASE d.nombre WHEN 'turbina' THEN '40 en_movimiento' WHEN 'bomba_agua' THEN '30 en_movimiento'
                     WHEN 'humidificador' THEN '7 inmovil' WHEN 'barrera' THEN '100 inmovil'
                     ELSE '40 inmovil' END AS esperado
FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
ORDER BY d.id_dispositivo;

CALL actualizar_actuadores();
SELECT 'Llamada 3' AS paso, d.nombre, a.posicion, a.movimiento,
       CASE d.nombre WHEN 'turbina' THEN '50 en_movimiento' WHEN 'bomba_agua' THEN '5 en_movimiento'
                     WHEN 'humidificador' THEN '7 inmovil' WHEN 'barrera' THEN '100 inmovil'
                     ELSE '40 inmovil' END AS esperado
FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
ORDER BY d.id_dispositivo;

CALL actualizar_actuadores();
SELECT 'Llamada 4' AS paso, d.nombre, a.posicion, a.movimiento,
       CASE d.nombre WHEN 'turbina' THEN '60 inmovil' WHEN 'bomba_agua' THEN '3 inmovil'
                     WHEN 'humidificador' THEN '7 inmovil' WHEN 'barrera' THEN '100 inmovil'
                     ELSE '40 inmovil' END AS esperado
FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
ORDER BY d.id_dispositivo;

-- Posición ya en la consigna pero marcado en movimiento: pasa a inmóvil sin moverse
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.movimiento = 'en_movimiento' WHERE d.nombre = 'camara';
CALL actualizar_actuadores();
SELECT 'Cámara' AS paso, d.nombre, a.posicion, a.movimiento, '40 inmovil' AS esperado
FROM actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
WHERE d.nombre = 'camara';

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM actuador WHERE posicion <> 0 OR consigna <> 0) AS movidos;
