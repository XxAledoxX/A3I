-- Pruebas de db/024_auditoria.sql: el registro solo admite INSERT y SELECT
-- Lanzar con: sudo mariadb --force < tests/sql/pruebas_024.sql
-- Las 5 modificaciones marcadas con "FALLA" tienen que dar error, también con root.
-- ROLLBACK al final.

USE a3i_auditoria;
START TRANSACTION;

-- Válida: una acción de cientifico1 sobre un dispositivo
INSERT INTO registro (id_usuario, login, perfil, accion, objeto, id_objeto, detalle)
VALUES (1, 'cientifico1', 'cientificos', 'fijar_consigna', 'dispositivo', 1, 'Prueba');
SET @r = LAST_INSERT_ID();
SELECT 'Válida insertada' AS paso, COUNT(*) AS filas FROM registro;

-- 1. FALLA (registro_sin_cambios): cambiar una fila
UPDATE registro SET detalle = 'Cambiado' WHERE id_registro = @r;

-- 2. FALLA (registro_sin_cambios): cambiar la primera fila, la del reset
UPDATE registro SET fecha = NOW() WHERE accion = 'crear_registro';

-- 3. FALLA (registro_sin_borrados): borrar una fila
DELETE FROM registro WHERE id_registro = @r;

-- 4. FALLA (ck_registro_accion): acción vacía
INSERT INTO registro (accion) VALUES ('');

-- 5. FALLA (ck_registro_objeto): id de objeto sin decir qué es
INSERT INTO registro (accion, id_objeto) VALUES ('prueba', 3);

SELECT 'Tras los fallos' AS paso, COUNT(*) AS filas,
       (SELECT detalle FROM registro WHERE id_registro = @r) AS detalle_sin_cambiar
FROM registro;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso, COUNT(*) AS filas FROM registro;
