// Se ejecuta una sola vez, al crear el volumen de MongoDB.
// Crea la colección del log, sus índices y un usuario de la aplicación que SOLO puede insertar y leer:
// así el log no se puede modificar ni borrar desde la aplicación (HU-05, OWASP A08).
const db2 = db.getSiblingDB("auditoria");
db2.createCollection("registro_auditoria");
db2.registro_auditoria.createIndex({ outbox_id: 1 }, { unique: true });   // evita duplicados si el envío se reintenta
db2.registro_auditoria.createIndex({ fecha_hora: -1 });
db2.registro_auditoria.createIndex({ calificacion_id: 1, fecha_hora: -1 });
db2.registro_auditoria.createIndex({ usuario_correo: 1 });
db2.createRole({
  role: "soloInsertarLeer",
  privileges: [{ resource: { db: "auditoria", collection: "registro_auditoria" }, actions: ["insert", "find"] }],
  roles: []
});
db2.createUser({
  user: process.env.MONGO_APP_USER,
  pwd: process.env.MONGO_APP_PASSWORD,
  roles: ["soloInsertarLeer"]
});
