# Update clients

Clients use the dyndns2 protocol to update their domain names with their
current IP addresses. The credentials use your **username** and the 
individual **password of the hostname** (not your account password),
via HTTP Basic auth.

The update protocol comes from DynDNS, which describes it in
[Perform Update](https://help.dyn.com/perform-update.html) and
[Return Codes](https://help.dyn.com/return-codes.html). 

This page describes how ddserver implements it.

## Request

```
GET https://ddserver.example.org/nic/update?hostname=HOSTNAME&myip=ADDRESS
```

- `hostname` – full name, e.g. `myhost.dyn.example.org`. Up to 20, separated
  by commas, if they share the password.
- `myip` – IPv4, IPv6, or both separated by a comma. Without `myip`, the address
  of the request is used. An address of the other protocol which is not sent
  stays unchanged.

`https://ddserver.example.org/nic/ip` returns your current address.

## Answers

One line per hostname:

| Answer | Meaning |
|---|---|
| `good ADDRESS` | Changed. |
| `nochg ADDRESS` | Address was already set. |
| `badauth` | Missing login, wrong password, or account not active. |
| `nohost` | Unknown hostname or username. |
| `badagent` | Invalid `myip`. |
| `numhost` | More than 20 hostnames. |
| `911` | Server error, try again later. |

After `badauth`, `nohost` or `badagent`, fix the settings before trying again.

## Examples

Some examples of how a client can send updates.

### Curl

Install curl and use the following command.

```sh
curl -u 'USERNAME:HOSTPASSWORD' \
  'https://ddserver.example.org/nic/update?hostname=myhost.dyn.example.org&myip=192.0.2.1'
```

### ddclient

Install ddclient and use the following configuration.

```ini
protocol=dyndns2
ssl=yes
server=ddserver.example.org
login='USERNAME'
password='HOSTPASSWORD'
usev4=webv4
webv4=https://ipv4.ddserver.example.org/nic/ip
usev6=webv6
webv6=https://ipv6.ddserver.example.org/nic/ip
myhost.dyn.example.org
```

- `ipv4.` and `ipv6.` are names of the server with only an A or only an AAAA
  record, so that `/nic/ip` returns the address of that protocol. Without them,
  use `https://ddserver.example.org/nic/ip` for `webv4` and leave out `usev6`
  and `webv6`. The host page in the web interface shows the configuration for
  your server.
- ddclient misreads some special characters in passwords, such as `#` or `\`,
  even in quotes. If it answers `badauth` although the password is right, choose
  a host password without them.

## Routers

Choose "dyndns2", "DynDNS" or a custom provider with:

- Server: `ddserver.example.org`
- Update URL, if asked for:
  `https://ddserver.example.org/nic/update?hostname=<domain>&myip=<ipaddr>,<ip6addr>`
  (placeholder names differ by router)
- Your username, and the password of the hostname

Credentials in the URL (`?username=...&password=...`) do not work; only HTTP
Basic auth does.

### OpenWrt

Install `ddns-scripts`, `curl` and `ca-bundle` for HTTPS. In `/etc/config/ddns`:

```
config service 'ddserver'
	option enabled '1'
	option domain 'myhost.dyn.example.org'
	option lookup_host 'myhost.dyn.example.org'
	option username 'USERNAME'
	option password 'HOSTPASSWORD'
	option update_url 'https://[USERNAME]:[PASSWORD]@ddserver.example.org/nic/update?hostname=[DOMAIN]&myip=[IP]'
	option use_https '1'
	option cacert '/etc/ssl/certs'
	option dns_server '192.0.2.53'
```

Then `/etc/init.d/ddns restart`; the log is in `logread -e ddns`.

- `[USERNAME]:[PASSWORD]@` in the URL is sent as HTTP Basic auth.
- Give the hostname a first address in the web interface. ddns-scripts looks up
  `lookup_host` before each update and, if that fails, retries instead of sending
  the update, forever.
- `dns_server` is the primary DNS server of the zone: a local resolver may remember
  for a while that the name did not exist.

### UniFi

Settings → Internet → the WAN connection → Dynamic DNS:

- Service: `Custom`
- Hostname: `myhost.dyn.example.org`
- Username: your username
- Password: the password of the hostname
- Server: `ddserver.example.org/nic/update?hostname=%h&myip=%i`, without
  `https://`

UniFi sends an update only when its address changes, so give the hostname a first
address in the web interface. To see what it sends, log in with SSH and run
`inadyn -1 -l debug -n -f /run/ddns-<interface>-inadyn.conf`.
