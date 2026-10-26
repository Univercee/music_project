# Rspamd talks to Postfix as a milter, and scans what it is given itself (entrypoint.sh).
milter = yes;
timeout = 120s;
bind_socket = "127.0.0.1:11332";
count = 1;
upstream "local" {
  default = yes;
  self_scan = yes;
}
