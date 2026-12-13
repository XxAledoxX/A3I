-- Pruebas de db/027_alarmas_acceso.sql: alarmas por el estado de la cámara y la barrera
-- Lanzar con: sudo mariadb --force < tests/sql/pruebas_027.sql
-- La 7, marcada con "FALLA", tiene que dar error.
-- ROLLBACK al final.

USE a3i;
START TRANSACTION;

SET @inicio = (SELECT IFNULL(MAX(id_alarma), 0) FROM alarma_acceso);

-- 1. Cámara sin conexión: alarma alta
UPDATE dispositivo SET estado = 'sin_conexion' WHERE nombre = 'camara';
-- 2. NO repite mientras la anterior esté sin atender
UPDATE dispositivo SET estado = 'operativo' WHERE nombre = 'camara';
UPDATE dispositivo SET estado = 'sin_conexion' WHERE nombre = 'camara';
-- 3. Barrera a revisar: alarma alta
UPDATE dispositivo SET estado = 'a_revisar' WHERE nombre = 'barrera';
-- 4. NO: la cámara en mantenimiento no es una caída
UPDATE dispositivo SET estado = 'mantenimiento' WHERE nombre = 'camara';
-- 5. NO: otros dispositivos no dan alarma de acceso
UPDATE dispositivo SET estado = 'sin_conexion' WHERE nombre = 'turbina';

SELECT al.tipo, al.prioridad, d.nombre AS dispositivo, al.detalle
FROM alarma_acceso al
JOIN dispositivo d ON d.id_dispositivo = al.id_dispositivo
WHERE al.id_alarma > @inicio
ORDER BY al.id_alarma;

SELECT 'Alarmas nuevas (tienen que ser 2)' AS paso, COUNT(*) AS filas
FROM alarma_acceso WHERE id_alarma > @inicio;

-- 6. Atendida la de la cámara, una caída nueva sí da otra alarma
UPDATE alarma_acceso SET id_atendida_por = 1, fecha_atendida = NOW()
WHERE id_alarma > @inicio AND tipo = 'camara_caida';
UPDATE dispositivo SET estado = 'operativo' WHERE nombre = 'camara';
UPDATE dispositivo SET estado = 'sin_conexion' WHERE nombre = 'camara';

SELECT 'Tras atender y volver a caer (tienen que ser 3)' AS paso, COUNT(*) AS filas
FROM alarma_acceso WHERE id_alarma > @inicio;

-- 7. FALLA (ck_alarma_atendida): atendida sin fecha
UPDATE alarma_acceso SET fecha_atendida = NULL WHERE id_alarma > @inicio AND tipo = 'camara_caida'
  AND id_atendida_por IS NOT NULL;

ROLLBACK;
