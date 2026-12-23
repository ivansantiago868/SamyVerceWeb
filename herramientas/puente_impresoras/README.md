# Puente de impresoras

Lee el estado de las Bambu por la red local y lo manda a `samyverce.com`, que lo muestra en
`/taller/impresoras/`. **Solo escucha**: no imprime, no pausa ni cambia nada en las impresoras.
Bambu Handy y Bambu Studio siguen funcionando igual.

- Corre en el contenedor `impresion` (CT104) del GMKtec, como servicio `puente-impresoras`.
- Los códigos de acceso viven solo en `/etc/puente-impresoras/config.json` de ese contenedor.
- La llave (`PUENTE_IMPRESORAS_KEY` en Fly, `/etc/puente-impresoras/llave` en el contenedor) solo
  sirve para reportar estados.
- Guarda el certificado de cada impresora y no se conecta a otro equipo que use su IP.

## Instalar (dentro del contenedor, como root)

```bash
apt install -y python3-paho-mqtt
useradd --system --no-create-home puente
install -d /opt/puente-impresoras && install -d -m 750 -g puente /etc/puente-impresoras
# copiar *.py a /opt/puente-impresoras, el .service a /etc/systemd/system y la llave a /etc/puente-impresoras/llave
python3 /opt/puente-impresoras/configurar.py 172.168.0.90 172.168.0.91
systemctl enable --now puente-impresoras
```

Si cambias el código de acceso, la IP o una impresora, vuelve a correr `configurar.py` y reinicia el
servicio. Registro: `journalctl -u puente-impresoras`.

## Pruebas

```bash
python3 herramientas/puente_impresoras/tests/test_puente.py
```
