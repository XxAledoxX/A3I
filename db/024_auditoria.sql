-- Registro de auditoría (RF-087): BD aparte en la que solo se inserta y se lee.
-- Las filas las meterán los triggers de RF-088; ningún usuario de la app
-- tiene permisos aquí, así que tampoco puede escribir registros falsos.
-- Los triggers no paran un DROP o un TRUNCATE de root: eso queda fuera de la app

SET NAMES utf8mb4;

DROP DATABASE IF EXISTS a3i_auditoria;
CREATE DATABASE a3i_auditoria CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE a3i_auditoria;

-- Sin FK a a3i.usuario: se copian login y perfil para que el registro siga
-- entendiéndose aunque la cuenta cambie, y para poder apuntar intentos de
-- cuentas que no existen
CREATE TABLE registro (
    id_registro BIGINT UNSIGNED                          NOT NULL AUTO_INCREMENT,
    fecha       DATETIME(3)                              NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    id_usuario  INT                                      NULL,
    login       VARCHAR(30)                              NULL,
    perfil      ENUM('cientificos', 'seguridad', 'tech') NULL,
    accion      VARCHAR(40)                              NOT NULL,
    objeto      VARCHAR(30)                              NULL,
    id_objeto   INT                                      NULL,
    detalle     VARCHAR(500)                             NULL,
    CONSTRAINT pk_registro          PRIMARY KEY (id_registro),
    CONSTRAINT ck_registro_accion   CHECK (accion <> ''),
    CONSTRAINT ck_registro_objeto   CHECK (id_objeto IS NULL OR objeto IS NOT NULL),
    INDEX ix_registro_fecha (fecha),
    INDEX ix_registro_usuario (id_usuario, fecha)
);

DELIMITER //

CREATE TRIGGER registro_sin_cambios BEFORE UPDATE ON registro
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'El registro de auditoría no se puede modificar';
END //

CREATE TRIGGER registro_sin_borrados BEFORE DELETE ON registro
FOR EACH ROW
BEGIN
    SIGNAL SQLSTATE '45000'
        SET MESSAGE_TEXT = 'El registro de auditoría no se puede borrar';
END //

DELIMITER ;

-- Primera fila: cuándo se creó el registro
INSERT INTO registro (accion, detalle)
VALUES ('crear_registro', 'Registro de auditoría creado por db/024_auditoria.sql');
