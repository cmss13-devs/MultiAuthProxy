# CM14 MultiAuthProxy

Run `docker compose up --build` for local testing. Compose binds TCP 9119 on
loopback and persists routing hints in the named store volume. It mounts
`authServers.docker.json` as `/opt/proxy/authServers.json` read-only. The Docker
and native configs must have the same three providers. Override the CM URL
in a separate staging copy if the broker is hosted elsewhere.

Use the existing private network for a containerized game. Set its
`auth.server` to `http://cm14-multiauthproxy:9119/` on that network or
`http://127.0.0.1:9119/` for a host process using the published port.
Keep the trailing slash. Do not publish 9119 to the internet.

Before switching, verify the CM broker responds with JSON at
`/api/ss14auth/ready` and its caller allowlist accepts the proxy. Keep the
broker's own Wizden forwarding disabled. Restart the proxy after config
changes. Test stock Wizden, CM, and stock Wizden again for one linked UUID.
Confirm an unavailable CM upstream does not block the other providers.
Rollback by removing the CM upstream from the mounted config and restarting.
Routing hints to removed providers are ignored.

Run the offline regression check from the repository root.

```sh
dotnet publish -c Release -o bin/check
python3 tests/check_routes.py bin/check/Content.MultiAuthProxy.dll
```
