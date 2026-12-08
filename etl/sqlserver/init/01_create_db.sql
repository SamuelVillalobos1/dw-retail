-- Crea la base de la Cadena 2 si no existe (el nombre viene de MSSQL_DB en .env)
IF DB_ID('$(DB_NAME)') IS NULL
    CREATE DATABASE [$(DB_NAME)];
GO
