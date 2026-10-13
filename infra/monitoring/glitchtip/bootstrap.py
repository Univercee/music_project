"""First set-up of GlitchTip: an account, an organization and the two projects.

Run it once, inside the container (docs/monitoring.md):

    docker compose ... exec -T \
        -e GLITCHTIP_ADMIN_EMAIL=you@example.com -e GLITCHTIP_ADMIN_PASSWORD=... \
        glitchtip ./manage.py shell < infra/monitoring/glitchtip/bootstrap.py

It prints the two addresses (DSNs) to put into .env. Running it again changes
nothing and prints them again. The address for the browser names the
application's own origin: the gateway passes the reports on, so the page talks to
nobody but its own server.
"""

import os
from urllib.parse import urlsplit

from apps.organizations_ext.constants import OrganizationUserRole
from apps.organizations_ext.models import Organization
from apps.projects.models import Project, ProjectKey
from apps.teams.models import Team
from apps.users.models import User

email = os.environ["GLITCHTIP_ADMIN_EMAIL"].strip().lower()
password = os.environ["GLITCHTIP_ADMIN_PASSWORD"]
name = os.environ.get("FML_APP_NAME", "ProjectMusic")
public = os.environ.get("FML_PUBLIC_URL", "http://localhost:8080").rstrip("/")

user = User.objects.filter(email=email).first()
if user is None:
    user = User.objects.create_superuser(email=email, password=password)

organization, _ = Organization.objects.get_or_create(slug="projectmusic", defaults={"name": name})
if not organization.users.filter(pk=user.pk).exists():
    organization.add_user(user, role=OrganizationUserRole.OWNER)
team, _ = Team.objects.get_or_create(slug="operations", organization=organization)
member = organization.organization_users.get(user=user)
team.members.add(member)


def project(title: str, platform: str) -> ProjectKey:
    """The project of one side of the application, made once.

    Found by its platform, of which the organization has one each. Not by a slug:
    GlitchTip writes the slug itself, from the name, so a slug given here is never
    found again, and every run made another project with another address.
    """
    found = Project.objects.filter(organization=organization, platform=platform).order_by("id").first()
    if found is None:
        found = Project.objects.create(organization=organization, name=title, platform=platform)
    found.teams.add(team)
    key = ProjectKey.objects.filter(project=found).order_by("id").first()
    return key or ProjectKey.objects.create(project=found)


backend = project(f"{name}: backend", "python-fastapi")
frontend = project(f"{name}: browser", "javascript-react")

# The backend reports from inside the stack, by the service's name.
internal = f"http://{backend.public_key_hex}@glitchtip:8000/{backend.project_id}"
# The browser reports to the application's origin; the gateway forwards it.
origin = urlsplit(public)
external = f"{origin.scheme}://{frontend.public_key_hex}@{origin.netloc}/{frontend.project_id}"

print()
print("GlitchTip is set up. Sign in with", email)
print("Put these two lines into .env, then rebuild and restart the application:")
print()
print(f"FML_ERROR_REPORTING_DSN={internal}")
print(f"FML_FRONTEND_ERROR_REPORTING_DSN={external}")
