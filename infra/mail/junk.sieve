# Mail that Rspamd marked as spam (dovecot.conf) goes to Junk, not to the inbox.
require ["fileinto"];
if header :is "X-Spam" "Yes" {
  fileinto "Junk";
  stop;
}
