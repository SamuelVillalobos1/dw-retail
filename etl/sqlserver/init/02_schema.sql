-- =====================================================================
-- Cadena 2 (SQL Server) - Sistema OLTP normalizado
-- Nombres, tipos y vocabulario distintos a la Cadena 1 a propósito.
-- Es repetible: se puede correr varias veces sin romper nada.
-- =====================================================================
USE [$(DB_NAME)];
GO

-- ---------- Catálogos ----------
IF OBJECT_ID(N'dbo.CanalVenta', N'U') IS NULL
CREATE TABLE dbo.CanalVenta (
    IdCanal       INT IDENTITY(1,1) PRIMARY KEY,
    NombreCanal   NVARCHAR(50) NOT NULL UNIQUE,
    FechaCreacion DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer        ROWVERSION,
    Eliminado     BIT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID(N'dbo.Familia', N'U') IS NULL      -- "Familia" = categoría de producto
CREATE TABLE dbo.Familia (
    IdFamilia     INT IDENTITY(1,1) PRIMARY KEY,
    NombreFamilia NVARCHAR(80) NOT NULL UNIQUE,
    FechaCreacion DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer        ROWVERSION,
    Eliminado     BIT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID(N'dbo.Distribuidor', N'U') IS NULL  -- = proveedor
CREATE TABLE dbo.Distribuidor (
    IdDistribuidor INT IDENTITY(1,1) PRIMARY KEY,
    RazonSocial    NVARCHAR(120) NOT NULL,
    Pais           NVARCHAR(60) NULL,
    Contacto       NVARCHAR(120) NULL,
    FechaCreacion  DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer         ROWVERSION,
    Eliminado      BIT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID(N'dbo.Sucursal', N'U') IS NULL      -- = tienda
CREATE TABLE dbo.Sucursal (
    IdSucursal     INT IDENTITY(1,1) PRIMARY KEY,
    NombreSucursal NVARCHAR(100) NOT NULL,
    Provincia      NVARCHAR(40) NOT NULL,
    Canton         NVARCHAR(60) NULL,
    Direccion      NVARCHAR(200) NULL,
    FechaCreacion  DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer         ROWVERSION,
    Eliminado      BIT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID(N'dbo.Cliente', N'U') IS NULL
CREATE TABLE dbo.Cliente (
    IdCliente      INT IDENTITY(1,1) PRIMARY KEY,
    NombreCompleto NVARCHAR(120) NOT NULL,
    Correo         NVARCHAR(120) NOT NULL UNIQUE,   -- obligatorio y único: el warehouse empareja clientes por correo
    Provincia      NVARCHAR(40) NULL,
    FechaAlta      DATE NOT NULL DEFAULT CAST(SYSDATETIME() AS DATE),
    FechaCreacion  DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer         ROWVERSION,
    Eliminado      BIT NOT NULL DEFAULT 0
);
GO

-- ---------- Artículos (costo y precio actuales; el historial lo guarda el DW con SCD2) ----------
IF OBJECT_ID(N'dbo.Articulo', N'U') IS NULL      -- = producto
CREATE TABLE dbo.Articulo (
    IdArticulo     INT IDENTITY(1,1) PRIMARY KEY,
    Codigo         NVARCHAR(30) NOT NULL UNIQUE,
    Descripcion    NVARCHAR(150) NOT NULL,
    IdFamilia      INT NOT NULL REFERENCES dbo.Familia(IdFamilia),
    IdDistribuidor INT NOT NULL REFERENCES dbo.Distribuidor(IdDistribuidor),
    CostoUnit      DECIMAL(18,2) NOT NULL CHECK (CostoUnit >= 0),
    PrecioVenta    DECIMAL(18,2) NOT NULL CHECK (PrecioVenta >= 0),
    Activo         BIT NOT NULL DEFAULT 1,
    FechaCreacion  DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer         ROWVERSION,
    Eliminado      BIT NOT NULL DEFAULT 0
);
GO

-- ---------- Facturación ----------
IF OBJECT_ID(N'dbo.Factura', N'U') IS NULL       -- = venta
CREATE TABLE dbo.Factura (
    IdFactura     BIGINT IDENTITY(1,1) PRIMARY KEY,
    FechaHora     DATETIME2(0) NOT NULL,          -- hora local de Costa Rica
    IdSucursal    INT NOT NULL REFERENCES dbo.Sucursal(IdSucursal),
    IdCanal       INT NOT NULL REFERENCES dbo.CanalVenta(IdCanal),
    IdCliente     INT NULL REFERENCES dbo.Cliente(IdCliente),
    MontoTotal    DECIMAL(18,2) NOT NULL CHECK (MontoTotal >= 0),   -- en colones
    FechaCreacion DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer        ROWVERSION,
    Eliminado     BIT NOT NULL DEFAULT 0
);
GO

IF OBJECT_ID(N'dbo.FacturaLinea', N'U') IS NULL  -- = detalle_venta
CREATE TABLE dbo.FacturaLinea (
    IdLinea       BIGINT IDENTITY(1,1) PRIMARY KEY,
    IdFactura     BIGINT NOT NULL REFERENCES dbo.Factura(IdFactura),
    IdArticulo    INT NOT NULL REFERENCES dbo.Articulo(IdArticulo),
    Cantidad      INT NOT NULL CHECK (Cantidad > 0),
    PrecioUnit    DECIMAL(18,2) NOT NULL CHECK (PrecioUnit >= 0),   -- precio al momento de la venta
    FechaCreacion DATETIME2(3) NOT NULL DEFAULT SYSUTCDATETIME(),
    RowVer        ROWVERSION,
    Eliminado     BIT NOT NULL DEFAULT 0
);
GO

-- ---------- Índices: el ETL filtra y ordena por RowVer ----------
DECLARE @t SYSNAME, @sql NVARCHAR(400);
DECLARE c CURSOR FOR
    SELECT v.n FROM (VALUES ('CanalVenta'),('Familia'),('Distribuidor'),('Sucursal'),
                            ('Cliente'),('Articulo'),('Factura'),('FacturaLinea')) AS v(n);
OPEN c; FETCH NEXT FROM c INTO @t;
WHILE @@FETCH_STATUS = 0
BEGIN
    IF NOT EXISTS (SELECT 1 FROM sys.indexes
                   WHERE name = 'IX_' + @t + '_RowVer' AND object_id = OBJECT_ID('dbo.' + @t))
    BEGIN
        SET @sql = N'CREATE INDEX IX_' + @t + N'_RowVer ON dbo.' + @t + N'(RowVer)';
        EXEC (@sql);
    END
    FETCH NEXT FROM c INTO @t;
END
CLOSE c; DEALLOCATE c;
GO

-- Índices de apoyo para los joins y por fecha
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='IX_FacturaLinea_IdFactura')
    CREATE INDEX IX_FacturaLinea_IdFactura ON dbo.FacturaLinea(IdFactura);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='IX_Factura_FechaHora')
    CREATE INDEX IX_Factura_FechaHora ON dbo.Factura(FechaHora);
GO
