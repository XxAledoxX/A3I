-- Pruebas de las restricciones de db/019_accion_restringida.sql
-- Lanzar con: sudo mariadb --force < tests/sql/pruebas_019.sql
-- Las 3 modificaciones marcadas con "FALLA" tienen que dar error. ROLLBACK al final.

USE a3i;
START TRANSACTION;

-- Datos válidos: una acción restringida de cientifico1 sobre la bomba, al 90 % y ya usada
INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
VALUES ('accion_restringida', 'Prueba',
        (SELECT id_usuario FROM usuario WHERE login = 'cientifico1'),
        (SELECT id_sector FROM sector WHERE nombre = 'cientifico'), 30);
SET @s = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_dispositivo, consigna, fecha_orden)
VALUES (@s, (SELECT id_dispositivo FROM dispositivo WHERE nombre = 'bomba_agua'), 90, NOW());
SET @o = LAST_INSERT_ID();
SELECT 'Válidas insertadas' AS paso,
       (SELECT COUNT(*) FROM objetivo_solicitud WHERE consigna IS NOT NULL) AS con_consigna;

-- 1. FALLA (ck_objetivo_consigna): consigna por encima de 100
UPDATE objetivo_solicitud SET consigna = 101 WHERE id_objetivo = @o;

-- 2. FALLA (ck_objetivo_consigna): consigna en un objetivo que es un usuario
UPDATE objetivo_solicitud
SET id_dispositivo = NULL,
    id_usuario = (SELECT id_usuario FROM usuario WHERE login = 'cientifico1')
WHERE id_objetivo = @o;

-- 3. FALLA (ck_objetivo_orden): marca de usado sin consigna
UPDATE objetivo_solicitud SET consigna = NULL WHERE id_objetivo = @o;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM objetivo_solicitud WHERE consigna IS NOT NULL) AS con_consigna;
