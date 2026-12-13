-- Pruebas de db/032_cambio_nivel.sql: el CHECK del nivel pedido (010) y quién aprueba un
-- cambio de nivel (puede_aprobar, 014). Lanzar con: sudo mariadb --force < tests/sql/pruebas_032.sql
-- La solicitud se mete a mano (con root no se puede llamar a crear_cambio_nivel: comprueba
-- el usuario de BD). La modificación marcada con "FALLA" tiene que dar error; en cada
-- fila, ok tiene que salir 1. ROLLBACK al final.

USE a3i;
START TRANSACTION;

SELECT 'cambio_nivel en el ENUM' AS paso,
       COLUMN_TYPE LIKE '%''cambio_nivel''%' AS ok
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'a3i' AND TABLE_NAME = 'solicitud' AND COLUMN_NAME = 'tipo';

SET @tech1 = (SELECT id_usuario FROM usuario WHERE login = 'tech1');

-- Un jefe de perfil de Seguridad con nivel 4, solo para esta prueba: no puede aprobar
-- el cambio de su propio nivel
INSERT INTO usuario (nombre, login, hash_contrasena, rango, nivel, perfil, id_sector)
VALUES ('Prueba 032', 'prueba_032', 'sin hash', 'jefe_perfil', 4, 'seguridad',
        (SELECT id_sector FROM sector WHERE nombre = 'general'));
SET @jefe = LAST_INSERT_ID();

-- tech1 pide bajar al jefe de prueba a nivel 3
INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
VALUES ('cambio_nivel', 'Prueba 032', @tech1,
        (SELECT id_sector FROM usuario WHERE id_usuario = @jefe), 30);
SET @s_nivel = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_usuario, nivel) VALUES (@s_nivel, @jefe, 3);

SELECT 'Solicitudes creadas' AS paso,
       (SELECT COUNT(*) FROM solicitud s JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
        WHERE s.motivo = 'Prueba 032' AND o.nivel = 3) AS solicitudes;

-- 1. FALLA (ck_objetivo_nivel): nivel 5
UPDATE objetivo_solicitud SET nivel = 5 WHERE id_solicitud = @s_nivel;

SELECT 'El nivel sigue en 3' AS paso,
       (SELECT nivel FROM objetivo_solicitud WHERE id_solicitud = @s_nivel) = 3 AS ok;

-- Quién puede aprobarla
SELECT e.login, e.esperado,
       puede_aprobar(u.id_usuario, @s_nivel) AS puede,
       puede_aprobar(u.id_usuario, @s_nivel) = e.esperado AS ok
FROM (SELECT 'jefe_seg' AS login, 1 AS esperado
      UNION ALL SELECT 'subjefe_seg', 1
      UNION ALL SELECT 'prueba_032', 0
      UNION ALL SELECT 'jefesector_seg', 0
      UNION ALL SELECT 'jefe_cien', 0
      UNION ALL SELECT 'jefe_tech', 0) AS e
JOIN usuario u ON u.login = e.login;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM solicitud WHERE motivo = 'Prueba 032') AS solicitudes,
       (SELECT COUNT(*) FROM usuario WHERE login = 'prueba_032') AS usuarios;
