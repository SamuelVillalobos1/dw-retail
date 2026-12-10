// =====================================================================
// Cadena 3 (MongoDB) - Sistema OLTP con documentos embebidos
// Nombres y estructura distintos a las Cadenas 1 y 2 a propósito.
// Es repetible: se puede correr varias veces sin romper nada.
//   mongosh "$MONGODB_URI" /scripts/01_schema.js   (requiere MONGODB_DB)
// =====================================================================

const nombreDb = process.env.MONGODB_DB;
if (!nombreDb) throw new Error("Falta MONGODB_DB en el entorno");
const ddb = db.getSiblingDB(nombreDb);

// ---------- Crear o actualizar el validador ----------
// collMod no revalida los documentos que ya existen: solo aplica a inserts y updates
// nuevos, así que se puede correr siempre, haya datos o no.
// reglas: condiciones extra con $expr (opcional), para lo que $jsonSchema no puede validar.
function crearOActualizar(nombre, schema, reglas) {
  const validator = reglas
    ? { $and: [{ $jsonSchema: schema }, { $expr: reglas }] }
    : { $jsonSchema: schema };
  const opciones = {
    validator,
    validationLevel: "strict",
    validationAction: "error"
  };

  if (!ddb.getCollectionNames().includes(nombre)) {
    ddb.createCollection(nombre, opciones);
    print(`Creada: ${nombre}`);
    return;
  }

  ddb.runCommand({ collMod: nombre, ...opciones });
  const conDatos = ddb.getCollection(nombre).countDocuments({}, { limit: 1 }) > 0;
  print(`Esquema actualizado: ${nombre}` + (conDatos ? " (tiene datos: los viejos no se revalidan)" : ""));
}

// ---------- Piezas comunes ----------
const PROVINCIAS = ["San José", "Alajuela", "Cartago", "Heredia", "Guanacaste", "Puntarenas", "Limón"];
const EMAIL = { bsonType: "string", pattern: "^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$" };
const TELEFONO = { bsonType: "string", pattern: "^(\\+506)?[0-9]{8}$" };   // 8 dígitos de CR
const DINERO = { bsonType: "decimal", minimum: 0 };                        // NumberDecimal("15.99"), en USD

const DIRECCION = {
  bsonType: "object",
  required: ["province", "canton", "line1"],
  properties: {
    province: { enum: PROVINCIAS },
    canton:   { bsonType: "string" },
    district: { bsonType: "string" },
    line1:    { bsonType: "string" },
    line2:    { bsonType: "string" }
  }
};

// Campos de control que el ETL incremental necesita en todas las colecciones:
// updatedAt es el watermark e isDeleted permite ver los borrados (un delete físico no se detecta).
const CONTROL = {
  createdAt: { bsonType: "date" },
  updatedAt: { bsonType: "date" },
  isDeleted: { bsonType: "bool" }
};
const REQ_CONTROL = ["createdAt", "updatedAt", "isDeleted"];

// ---------- users (= cliente) ----------
crearOActualizar("users", {
  bsonType: "object",
  required: ["_id", "name", "email", "registrationDate", ...REQ_CONTROL],
  properties: {
    _id:              { bsonType: "binData" },               // UUID()
    name:             { bsonType: "string", minLength: 2 },
    email:            EMAIL,
    cellphone:        TELEFONO,
    gender:           { enum: ["Masculino", "Femenino", "no binario", "género fluido"] },   // valores exactos de la especificación
    birthDate:        { bsonType: "date" },
    registrationDate: { bsonType: "date" },
    address:          DIRECCION,
    isActive:         { bsonType: "bool" },
    ...CONTROL
  }
});

// ---------- branchStores (= tienda / sucursal) ----------
crearOActualizar("branchStores", {
  bsonType: "object",
  required: ["_id", "name", "address", ...REQ_CONTROL],
  properties: {
    _id:      { bsonType: "binData" },
    name:     { bsonType: "string", minLength: 2 },
    email:    EMAIL,
    phone:    TELEFONO,
    address:  DIRECCION,
    isActive: { bsonType: "bool" },
    ...CONTROL
  }
});

// ---------- suppliers (= proveedor) ----------
// Colección aparte: el warehouse versiona proveedores con SCD2 y necesita un id estable
// y un updatedAt propio para detectar cuándo cambia un proveedor.
crearOActualizar("suppliers", {
  bsonType: "object",
  required: ["_id", "name", ...REQ_CONTROL],
  properties: {
    _id:     { bsonType: "binData" },
    name:    { bsonType: "string", minLength: 2 },
    contact: { bsonType: "string" },
    email:   EMAIL,
    phone:   TELEFONO,
    address: DIRECCION,
    ...CONTROL
  }
});

// ---------- products (= producto / artículo) ----------
// Código de producto según la especificación: codigo_variante (propio de esta tienda) y
// equivalencias {sku, codigo_alt} opcional, que el warehouse usa para cruzar con las otras bases.
// codigo_variante no se puede editar después de creado (eso lo controla el frontend).
crearOActualizar("products", {
  bsonType: "object",
  required: ["_id", "codigo_variante", "name", "category", "supplierId", "cost", "price", ...REQ_CONTROL],
  properties: {
    _id:             { bsonType: "binData" },
    codigo_variante: { bsonType: "string", minLength: 3, maxLength: 30 },
    equivalencias: {
      bsonType: "object",
      minProperties: 1,
      additionalProperties: false,
      properties: {
        sku:        { bsonType: "string", minLength: 1 },
        codigo_alt: { bsonType: "string", minLength: 1 }
      }
    },
    name: { bsonType: "string", minLength: 2 },
    category: {
      bsonType: "object",
      required: ["name"],
      properties: {
        code: { bsonType: "string" },
        name: { bsonType: "string" }
      }
    },
    supplierId: { bsonType: "binData" },
    cost:  DINERO,
    price: DINERO,
    tags: {
      bsonType: "array",
      uniqueItems: true,
      items: { enum: ["House", "Work", "Appliances", "Other"] }
    },
    isActive: { bsonType: "bool" },
    ...CONTROL
  }
});

// ---------- inventory (stock por producto y tienda) ----------
// Va aparte de products: si estuviera embebido, cada venta cambiaría el updatedAt del
// producto y el ETL lo volvería a extraer aunque su precio y costo no cambiaran.
crearOActualizar("inventory", {
  bsonType: "object",
  required: ["_id", "productId", "branchStoreId", "stock", ...REQ_CONTROL],
  properties: {
    _id:           { bsonType: "binData" },
    productId:     { bsonType: "binData" },
    branchStoreId: { bsonType: "binData" },
    stock:         { bsonType: ["int", "long"], minimum: 0 },
    minStock:      { bsonType: ["int", "long"], minimum: 0 },   // punto de reorden
    ...CONTROL
  }
});

// ---------- sales (= venta + detalle_venta embebido) ----------
crearOActualizar("sales", {
  bsonType: "object",
  required: ["_id", "branchStoreId", "items", "total", "currency", "saleChannel",
             "paymentMethod", "status", "saleDate", ...REQ_CONTROL],
  properties: {
    _id:           { bsonType: "binData" },
    branchStoreId: { bsonType: "binData" },
    userId:        { bsonType: "binData" },   // opcional: venta sin cliente registrado
    items: {
      bsonType: "array",
      minItems: 1,
      maxItems: 10,                           // especificación: 1 a 10 líneas por factura
      items: {
        bsonType: "object",
        required: ["productId", "codigo_variante", "name", "unitPrice", "quantity", "subtotal"],
        properties: {
          productId:       { bsonType: "binData" },
          codigo_variante: { bsonType: "string" },
          name:            { bsonType: "string" },
          unitPrice: DINERO,                  // precio al momento de la venta
          quantity:  { bsonType: ["int", "long"], minimum: 1, maximum: 50 },   // 1 a 50 unidades
          discount:  DINERO,                  // monto, no porcentaje
          subtotal:  DINERO                   // unitPrice * quantity - discount
        }
      }
    },
    total:         DINERO,
    currency:      { enum: ["USD"] },        // la tienda 3 vende solo en dólares
    saleChannel:   { enum: ["WEB", "TIENDA", "APP"] },
    paymentMethod: { enum: ["EFECTIVO", "TARJETA", "SINPE", "TRANSFERENCIA"] },
    status:        { enum: ["PAGADA", "PENDIENTE", "ANULADA", "DEVUELTA"] },
    saleDate:      { bsonType: "date" },     // UTC; el ETL la pasa a hora de Costa Rica
    ...CONTROL
  }
}, {
  // Los montos tienen que cuadrar (decimal es exacto, así que se compara con $eq):
  // 1) cada línea: subtotal = unitPrice * quantity - discount
  // 2) la venta:  total = suma de los subtotales
  $and: [
    {
      $allElementsTrue: [{
        $map: {
          input: { $ifNull: ["$items", []] },
          as: "it",
          in: {
            $eq: [
              "$$it.subtotal",
              { $subtract: [
                { $multiply: ["$$it.unitPrice", "$$it.quantity"] },
                { $ifNull: ["$$it.discount", NumberDecimal("0")] }
              ] }
            ]
          }
        }
      }]
    },
    { $eq: ["$total", { $sum: "$items.subtotal" }] }
  ]
});

// ---------- Índices ----------
// createIndex es idempotente si las opciones no cambian.
// Índices de versiones anteriores del esquema que ya no aplican:
for (const [c, ix] of [["products", "ux_products_sku"]]) {
  if (ddb.getCollection(c).getIndexes().some(i => i.name === ix)) ddb.getCollection(c).dropIndex(ix);
}
// El ETL filtra y ordena por updatedAt (+ _id para desempatar dentro del mismo milisegundo).
for (const c of ["users", "branchStores", "suppliers", "products", "inventory", "sales"]) {
  ddb.getCollection(c).createIndex({ updatedAt: 1, _id: 1 }, { name: `ix_${c}_updatedAt` });
}
ddb.users.createIndex({ email: 1 }, { name: "ux_users_email", unique: true });
ddb.products.createIndex({ codigo_variante: 1 }, { name: "ux_products_codigo_variante", unique: true });
// Únicos solo cuando existen (equivalencias es opcional): dos productos no pueden apuntar al mismo código.
ddb.products.createIndex({ "equivalencias.sku": 1 }, {
  name: "ux_products_equiv_sku", unique: true,
  partialFilterExpression: { "equivalencias.sku": { $type: "string" } }
});
ddb.products.createIndex({ "equivalencias.codigo_alt": 1 }, {
  name: "ux_products_equiv_codigo_alt", unique: true,
  partialFilterExpression: { "equivalencias.codigo_alt": { $type: "string" } }
});
ddb.products.createIndex({ supplierId: 1 }, { name: "ix_products_supplierId" });
ddb.inventory.createIndex({ productId: 1, branchStoreId: 1 }, { name: "ux_inventory_product_branch", unique: true });
ddb.sales.createIndex({ saleDate: 1 }, { name: "ix_sales_saleDate" });
ddb.sales.createIndex({ branchStoreId: 1, saleDate: 1 }, { name: "ix_sales_branch_date" });
ddb.sales.createIndex({ userId: 1 }, { name: "ix_sales_userId", sparse: true });

print(`Listo: esquema de la Cadena 3 en la base ${nombreDb}`);
