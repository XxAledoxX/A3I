-- Pruebas de db/025_registro_acciones.sql: cada acción deja su fila en el registro
-- Lanzar con: sudo mariadb < tests/sql/pruebas_025.sql
-- Se hace a mano lo que harían los procedimientos (con root no se pueden llamar:
-- comprueban el usuario de BD). Al final se ve el registro de la prueba y ROLLBACK.

USE a3i;
START TRANSACTION;

SET @inicio = (SELECT MAX(id_registro) FROM a3i_auditoria.registro);
SET @seg1 = (SELECT id_usuario FROM usuario WHERE login = 'seguridad1');
SET @subjefe = (SELECT id_usuario FROM usuario WHERE login = 'subjefe_seg');
SET @cien1 = (SELECT id_usuario FROM usuario WHERE login = 'cientifico1');
SET @critico = (SELECT id_sector FROM sector WHERE nombre = 'critico');

-- 1. crear_solicitud
INSERT INTO solicitud (tipo, motivo, id_solicitante, id_sector, duracion_min)
VALUES ('acceso_sector', 'Prueba 025', @seg1, @critico, 30);
SET @s = LAST_INSERT_ID();

-- 2. aprobar_solicitud
INSERT INTO aprobacion (id_solicitud, id_usuario, decision, comentario)
VALUES (@s, @subjefe, 'aceptada', 'Adelante');
UPDATE solicitud SET estado = 'aceptada', fase = 'autorizada',
       fecha_caducidad = NOW() + INTERVAL 1 HOUR WHERE id_solicitud = @s;

-- 3. abrir_barrera (por la solicitud) y 4. cerrar_barrera (por el actuador)
UPDATE solicitud SET fecha_apertura = NOW(), id_usuario_apertura = @subjefe
WHERE id_solicitud = @s;
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.consigna = 100, a.fecha_consigna = NOW() - INTERVAL 1 MINUTE, a.id_usuario_consigna = @subjefe
WHERE d.nombre = 'barrera';
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.consigna = 0, a.fecha_consigna = NOW(), a.id_usuario_consigna = @seg1
WHERE d.nombre = 'barrera';

-- 5. iniciar_permiso y 6. cerrar_permiso
UPDATE solicitud SET fase = 'ejecucion', fecha_inicio = NOW(), id_ejecutor = @seg1
WHERE id_solicitud = @s;
UPDATE solicitud SET fase = 'cierre', fecha_cierre = NOW(), justificacion_cierre = 'Ya he salido'
WHERE id_solicitud = @s;

-- 7. fijar_consigna de un científico
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.consigna = 40, a.fecha_consigna = NOW(), a.id_usuario_consigna = @cien1
WHERE d.nombre = 'bomba_agua';

-- 8. NO se apunta: el simulador mueve la posición
UPDATE actuador a JOIN dispositivo d ON d.id_dispositivo = a.id_dispositivo
SET a.posicion = 10 WHERE d.nombre = 'bomba_agua';

-- 9. mover_camara
UPDATE camara SET giro = 30, inclinacion = -10, zoom = 2, fecha_cambio = NOW(),
       id_usuario_cambio = @seg1;

-- 10. cambiar_estado_dispositivo (sin usuario)
UPDATE dispositivo SET estado = 'mantenimiento' WHERE nombre = 'humidificador';

-- 11. login_fallido y 12. bloquear_cuenta
UPDATE usuario SET intentos_fallidos = intentos_fallidos + 1 WHERE id_usuario = @cien1;
UPDATE usuario SET estado = 'bloqueado' WHERE id_usuario = @cien1;

SELECT accion, login, perfil, objeto, id_objeto, detalle
FROM a3i_auditoria.registro
WHERE id_registro > @inicio
ORDER BY id_registro;

SELECT 'Filas nuevas (tienen que ser 11)' AS paso, COUNT(*) AS filas
FROM a3i_auditoria.registro WHERE id_registro > @inicio;

ROLLBACK;
