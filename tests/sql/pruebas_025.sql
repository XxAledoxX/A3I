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

-- 10. cambiar_estado_dispositivo: con usuario si lo pone el procedimiento y sin
-- usuario si el estado cambia sin él. Primero lo que hace marcar_a_revisar (028),
-- sin su solicitud: cientifico1 pasa el humidificador a a_revisar
SET @humidificador = (SELECT id_dispositivo FROM dispositivo WHERE nombre = 'humidificador');
UPDATE dispositivo SET id_usuario_estado = NULL WHERE id_dispositivo = @humidificador;
UPDATE dispositivo SET estado = 'a_revisar', id_usuario_estado = @cien1
WHERE id_dispositivo = @humidificador;
-- Y luego un cambio directo: sale sin usuario, no con el de cientifico1
UPDATE dispositivo SET estado = 'mantenimiento' WHERE id_dispositivo = @humidificador;

-- 11. login_fallido y 12. bloquear_cuenta
UPDATE usuario SET intentos_fallidos = intentos_fallidos + 1 WHERE id_usuario = @cien1;
UPDATE usuario SET estado = 'bloqueado' WHERE id_usuario = @cien1;

-- 13-17. Gestión de una alerta: asignar, terminar, devolver, terminar y resolver
SET @jefe_cien = (SELECT id_usuario FROM usuario WHERE login = 'jefe_cien');
SET @var = (SELECT id_variable FROM variable WHERE nombre = 'temperatura_ambiente');
INSERT INTO alerta (id_variable, tipo, id_lectura)
VALUES (@var, 'aviso', (SELECT MAX(id_lectura) FROM a3i_lecturas.lectura WHERE id_variable = @var));
SET @al = LAST_INSERT_ID();
UPDATE alerta SET estado = 'en_curso', id_encargado = @cien1, id_asignador = @jefe_cien,
       fecha_asignacion = NOW() WHERE id_alerta = @al;
UPDATE alerta SET estado = 'por_revisar', fecha_terminada = NOW() WHERE id_alerta = @al;
UPDATE alerta SET estado = 'en_curso', motivo_devolucion = 'Falta revisar el sensor',
       fecha_terminada = NULL WHERE id_alerta = @al;
UPDATE alerta SET estado = 'por_revisar', fecha_terminada = NOW() WHERE id_alerta = @al;
UPDATE alerta SET estado = 'resuelta', id_revisor = @jefe_cien, fecha_resolucion = NOW()
WHERE id_alerta = @al;

SELECT accion, login, perfil, objeto, id_objeto, detalle
FROM a3i_auditoria.registro
WHERE id_registro > @inicio
ORDER BY id_registro;

SELECT 'Filas nuevas (tienen que ser 17)' AS paso, COUNT(*) AS filas
FROM a3i_auditoria.registro WHERE id_registro > @inicio;

ROLLBACK;
