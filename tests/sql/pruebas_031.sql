-- Pruebas de db/031_estado_cuentas.sql: quién aprueba una baja y una reactivación
-- (puede_aprobar, 014). Lanzar con: sudo mariadb < tests/sql/pruebas_031.sql
-- Las solicitudes se meten a mano (con root no se puede llamar a crear_baja ni a
-- crear_reactivacion: comprueban el usuario de BD). En cada fila, ok tiene que salir 1.
-- ROLLBACK al final.

USE a3i;
START TRANSACTION;

SELECT 'baja_usuario y reactivacion_cuenta en el ENUM' AS paso,
       COLUMN_TYPE LIKE '%''baja_usuario''%'
           AND COLUMN_TYPE LIKE '%''reactivacion_cuenta''%' AS ok
FROM information_schema.COLUMNS
WHERE TABLE_SCHEMA = 'a3i' AND TABLE_NAME = 'solicitud' AND COLUMN_NAME = 'tipo';

SET @tech1 = (SELECT id_usuario FROM usuario WHERE login = 'tech1');

-- Un jefe de perfil de Científicos, solo para esta prueba: no puede aprobar su propia baja
INSERT INTO usuario (nombre, login, hash_contrasena, rango, nivel, perfil, id_sector)
VALUES ('Prueba 031', 'prueba_031', 'sin hash', 'jefe_perfil', 3, 'cientificos',
        (SELECT id_sector FROM sector WHERE nombre = 'critico'));
SET @jefe = LAST_INSERT_ID();

-- tech1 pide la baja del jefe de prueba y la reactivación de tech_desactivado
INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
VALUES ('baja_usuario', 'Prueba 031', @tech1,
        (SELECT id_sector FROM usuario WHERE id_usuario = @jefe), 30);
SET @s_baja = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_usuario) VALUES (@s_baja, @jefe);

INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
SELECT 'reactivacion_cuenta', 'Prueba 031', @tech1, id_sector, 30
FROM usuario WHERE login = 'tech_desactivado';
SET @s_reac = LAST_INSERT_ID();
INSERT INTO objetivo_solicitud (id_solicitud, id_usuario)
SELECT @s_reac, id_usuario FROM usuario WHERE login = 'tech_desactivado';

SELECT 'Solicitudes creadas' AS paso,
       (SELECT COUNT(*) FROM solicitud s JOIN objetivo_solicitud o ON o.id_solicitud = s.id_solicitud
        WHERE s.motivo = 'Prueba 031') AS solicitudes;

-- Quién puede aprobar cada una
SELECT e.cuenta, e.login, e.esperado,
       puede_aprobar(u.id_usuario, e.id_solicitud) AS puede,
       puede_aprobar(u.id_usuario, e.id_solicitud) = e.esperado AS ok
FROM (SELECT 'prueba_031 (baja)' AS cuenta, @s_baja AS id_solicitud, 'jefe_cien' AS login,
             1 AS esperado
      UNION ALL SELECT 'prueba_031 (baja)', @s_baja, 'subjefe_cien', 1
      UNION ALL SELECT 'prueba_031 (baja)', @s_baja, 'prueba_031', 0
      UNION ALL SELECT 'prueba_031 (baja)', @s_baja, 'jefesector_cien', 0
      UNION ALL SELECT 'prueba_031 (baja)', @s_baja, 'jefe_seg', 0
      UNION ALL SELECT 'prueba_031 (baja)', @s_baja, 'jefe_tech', 0
      UNION ALL SELECT 'tech_desactivado (reactivación)', @s_reac, 'jefe_tech', 1
      UNION ALL SELECT 'tech_desactivado (reactivación)', @s_reac, 'subjefe_tech', 1
      UNION ALL SELECT 'tech_desactivado (reactivación)', @s_reac, 'jefe_cien', 0
      UNION ALL SELECT 'tech_desactivado (reactivación)', @s_reac, 'jefe_seg', 0) AS e
JOIN usuario u ON u.login = e.login;

ROLLBACK;

SELECT 'Tras el ROLLBACK' AS paso,
       (SELECT COUNT(*) FROM solicitud WHERE motivo = 'Prueba 031') AS solicitudes,
       (SELECT COUNT(*) FROM usuario WHERE login = 'prueba_031') AS usuarios;
