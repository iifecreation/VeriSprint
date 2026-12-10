"""Store MCP/agent and SCIM bearer tokens as SHA-256 digests (finding S1)

Renames `workspaces.mcp_token` -> `mcp_token_hash` and
`workspace_sso_configs.scim_token` -> `scim_token_hash`, and replaces every
existing plaintext value with its SHA-256 hex digest in place, using
Postgres's built-in sha256(). The application hashes the presented token
the same way (app.auth.security.hash_api_token: sha256 of the stripped
UTF-8 string), so tokens already handed to customers keep working and
nobody has to rotate.

Downgrade renames the columns back but cannot recover plaintext from a
digest: after a downgrade every MCP and SCIM token must be rotated from
Settings. This is the only safe direction for a credential migration.

Revision ID: a9d4e7c2b1f3
Revises: e2f7a9c31d44
Create Date: 2026-12-10
"""
from alembic import op

revision = "a9d4e7c2b1f3"
down_revision = "e2f7a9c31d44"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("workspaces", "mcp_token", new_column_name="mcp_token_hash")
    op.execute("ALTER INDEX ix_workspaces_mcp_token RENAME TO ix_workspaces_mcp_token_hash")
    op.execute(
        "UPDATE workspaces SET mcp_token_hash = encode(sha256(convert_to(btrim(mcp_token_hash), 'UTF8')), 'hex') "
        "WHERE mcp_token_hash IS NOT NULL"
    )
    op.alter_column("workspace_sso_configs", "scim_token", new_column_name="scim_token_hash")
    op.execute("ALTER INDEX ix_workspace_sso_configs_scim_token RENAME TO ix_workspace_sso_configs_scim_token_hash")
    op.execute(
        "UPDATE workspace_sso_configs SET scim_token_hash = "
        "encode(sha256(convert_to(btrim(scim_token_hash), 'UTF8')), 'hex') WHERE scim_token_hash IS NOT NULL"
    )


def downgrade() -> None:
    # Digests cannot be reversed; tokens must be rotated after a downgrade.
    op.execute("ALTER INDEX ix_workspace_sso_configs_scim_token_hash RENAME TO ix_workspace_sso_configs_scim_token")
    op.alter_column("workspace_sso_configs", "scim_token_hash", new_column_name="scim_token")
    op.execute("ALTER INDEX ix_workspaces_mcp_token_hash RENAME TO ix_workspaces_mcp_token")
    op.alter_column("workspaces", "mcp_token_hash", new_column_name="mcp_token")
