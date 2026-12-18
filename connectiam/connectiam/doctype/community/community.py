import frappe
import json
from frappe import _
from frappe.model.document import Document


class Community(Document):
    def before_insert(self):
        # auto-assign workspace if creator belongs to one
        logged_user = frappe.session.user
        workspace_member = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": logged_user},
            fields=["workspace"]
        )
        if workspace_member:
            self.workspace = workspace_member[0].workspace

    def validate(self):
        self._validate_referents_are_allowed_users()

    def after_insert(self):
        # Ensure a Raven group exists and seed initial members
        try:
            self._ensure_community_raven_group()
            # Notify initial referents about assignment on first save
            for row in (self.referents or []):
                user_id = getattr(row, "user", None)
                if user_id:
                    self._notify_referent_assigned(user_id)
            # Perform a sync pass (no-op for referents since already seeded)
            self._sync_membership_and_notify()
        except Exception as e:
            _log_error(
                title="Community Raven Group Init Error",
                message=f"Error creating/syncing Raven group for Community {self.name}: {str(e)}",
            )

    def before_save(self):
        # Compute diffs to apply after save
        if not self.is_new():
            self.flags._old_referent_users = set(
                frappe.get_all(
                    "Child Referent - Community",
                    filters={"parent": self.name, "parenttype": "Community"},
                    pluck="user",
                    ignore_permissions=True,
                )
            )
            self.flags._old_beneficiaries = set(
                frappe.get_all(
                    "Child Beneficiary - Community",
                    filters={"parent": self.name, "parenttype": "Community"},
                    pluck="beneficiary",
                    ignore_permissions=True,
                )
            )

            new_referent_users = set([getattr(r, "user", None) for r in (self.referents or []) if getattr(r, "user", None)])
            new_beneficiaries = set([getattr(b, "beneficiary", None) for b in (self.beneficiaries or []) if getattr(b, "beneficiary", None)])

            self.flags._added_referent_users = new_referent_users - self.flags._old_referent_users
            self.flags._removed_referent_users = self.flags._old_referent_users - new_referent_users

            self.flags._added_beneficiaries = new_beneficiaries - self.flags._old_beneficiaries
            self.flags._removed_beneficiaries = self.flags._old_beneficiaries - new_beneficiaries

            # Track title/description changes to update Raven channel metadata after save
            try:
                db_vals = frappe.db.get_value(
                    "Community",
                    self.name,
                    ["community_name", "description"],
                    as_dict=True,
                )
            except Exception:
                db_vals = None

            if db_vals:
                old_title = (db_vals.get("community_name") or "").strip()
                old_desc = (db_vals.get("description") or "").strip()
                new_title = (self.community_name or "").strip()
                new_desc = (self.description or "").strip()

                self.flags._community_name_changed = (old_title != new_title)
                self.flags._description_changed = (old_desc != new_desc)

    def on_update(self):
        # Create group if missing and apply diffs
        try:
            self._ensure_community_raven_group()

            # Robust sync and notifications
            self._sync_membership_and_notify()

            # Update Raven channel metadata (name/description) if the corresponding fields changed
            self._update_raven_channel_metadata_if_changed()

        except Exception as e:
            _log_error(
                title="Community Raven Sync Error",
                message=f"Error syncing Raven members/notifications for Community {self.name}: {str(e)}",
            )

    def _validate_referents_are_allowed_users(self) -> None:
        """Ensure each selected user in the referents child table is an allowed user
        (i.e., is linked as `frappe_user` in either Referent or Volunteer doctypes).
        """
        if not getattr(self, "referents", None):
            return

        allowed_users = _get_allowed_community_user_names()
        for row in self.referents:
            user_id = getattr(row, "user", None)
            if not user_id:
                continue
            if user_id not in allowed_users:
                frappe.throw(
                    _("User {0} is not allowed. Only users linked to Referent/Volunteer or with those roles in your workspace are permitted.").format(user_id)
                )

    # --- Raven helpers and notifications ---

    def _ensure_community_raven_group(self) -> None:
        if getattr(self, "raven_channel", None) and frappe.db.exists("Raven Channel", self.raven_channel):
            return

        if not self.workspace:
            # Fetch latest workspace from DB if not present on the doc
            self.workspace = frappe.db.get_value("Community", self.name, "workspace")

        connectiam_workspace = frappe.get_doc("Connectiam Workspace", self.workspace)

        # Create a Raven Channel for the community (Private channel)
        raven_channel = frappe.get_doc({
            "doctype": "Raven Channel",
            "name": self.name,
            "type": "Private",
            "channel_name": self.community_name or self.name,
            "channel_description": (self.description or ""),
            "workspace": connectiam_workspace.raven_workspace,
        })
        raven_channel.insert(ignore_permissions=True)

        # Update the community with the channel ID
        self.db_set('raven_channel', raven_channel.name, update_modified=False)
        frappe.db.commit()
        # Also set on the in-memory doc for subsequent operations in this request
        self.raven_channel = raven_channel.name

        # Seed initial members
        self._sync_all_members_with_channel()

        # Remove Administrator from the channel if present
        admin_member = frappe.db.get_value("Raven Channel Member", {"channel_id": self.raven_channel, "user_id": "Administrator"}, "name")
        if admin_member:
            frappe.delete_doc("Raven Channel Member", admin_member, ignore_permissions=True)

        # Add bot user as admin if configured
        bot_email = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        if bot_email:
            self._add_user_to_channel(bot_email, is_admin=True)

    def on_trash(self):
        # Delete Raven channel when Community is deleted
        channel_name = getattr(self, "raven_channel", None) or frappe.db.get_value("Community", self.name, "raven_channel")
        if channel_name:
            try:
                self.raven_channel = None
                self.db_set('raven_channel', None, update_modified=False)
                frappe.delete_doc("Raven Channel", channel_name, ignore_permissions=True)
                frappe.db.commit()
            except Exception as e:
                _log_error(
                    title="Community Raven Channel Delete Error",
                    message=f"Failed to delete Raven channel {channel_name} for Community {self.name}: {str(e)}",
                )

    def _sync_all_members_with_channel(self) -> None:
        # Add all referents (admins)
        for row in (self.referents or []):
            user_id = getattr(row, "user", None)
            if user_id:
                self._add_user_to_channel(user_id, is_admin=True)

        # Add all beneficiaries (non-admin)
        for row in (self.beneficiaries or []):
            beneficiary_name = getattr(row, "beneficiary", None)
            if beneficiary_name:
                self._add_beneficiary_to_channel(beneficiary_name)

    def _add_user_to_channel(self, user_id: str, is_admin: bool) -> None:
        if not user_id or not self.raven_channel:
            return
        # Ensure the user can participate in Raven (has Raven User role/doc)
        self._ensure_raven_user(user_id)
        existing = frappe.db.get_value("Raven Channel Member", {"channel_id": self.raven_channel, "user_id": user_id}, "name")
        if existing:
            # Ensure admin flag matches desired state
            try:
                member_doc = frappe.get_doc("Raven Channel Member", existing)
                if bool(member_doc.is_admin) != bool(is_admin):
                    member_doc.is_admin = bool(is_admin)
                    member_doc.save(ignore_permissions=True)
            except Exception:
                pass
            return
        member = frappe.get_doc({
            "doctype": "Raven Channel Member",
            "channel_id": self.raven_channel,
            "user_id": user_id,
            "is_admin": bool(is_admin),
        })
        member.insert(ignore_permissions=True)

    def _remove_user_from_channel(self, user_id: str) -> None:
        if not user_id or not self.raven_channel:
            return
        existing = frappe.db.get_value("Raven Channel Member", {"channel_id": self.raven_channel, "user_id": user_id}, "name")
        if existing:
            frappe.delete_doc("Raven Channel Member", existing, ignore_permissions=True)

    def _add_beneficiary_to_channel(self, beneficiary_name: str) -> None:
        if not beneficiary_name:
            return
        try:
            beneficiary_doc = frappe.get_doc("Beneficiary", beneficiary_name)
            if beneficiary_doc.frappe_user:
                self._add_user_to_channel(beneficiary_doc.frappe_user, is_admin=False)
        except Exception:
            pass

    def _remove_beneficiary_from_channel(self, beneficiary_name: str) -> None:
        if not beneficiary_name:
            return
        try:
            user_id = frappe.db.get_value("Beneficiary", beneficiary_name, "frappe_user")
            if user_id:
                self._remove_user_from_channel(user_id)
        except Exception:
            pass

    def _get_channel_member_user_ids(self) -> set:
        if not self.raven_channel:
            return set()
        try:
            members = frappe.get_all(
                "Raven Channel Member",
                filters={"channel_id": self.raven_channel},
                pluck="user_id",
                ignore_permissions=True,
            )
        except Exception:
            members = []
        return set([m for m in members if m])

    def _get_desired_referent_user_ids(self) -> set:
        return set([getattr(r, "user", None) for r in (self.referents or []) if getattr(r, "user", None)])

    def _get_desired_beneficiary_user_ids(self) -> set:
        result = set()
        for row in (self.beneficiaries or []):
            beneficiary_name = getattr(row, "beneficiary", None)
            if not beneficiary_name:
                continue
            try:
                user_id = frappe.db.get_value("Beneficiary", beneficiary_name, "frappe_user")
            except Exception:
                user_id = None
            if user_id:
                result.add(user_id)
        return result

    def _sync_membership_and_notify(self) -> None:
        if not getattr(self, "raven_channel", None):
            return

        bot_email = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
        existing_members = self._get_channel_member_user_ids()
        desired_referents = self._get_desired_referent_user_ids()
        desired_beneficiaries = self._get_desired_beneficiary_user_ids()

        # Always notify referents when beneficiaries are added to the community (by name),
        # regardless of whether the beneficiary has a Raven user yet. Use a set to avoid
        # double notifications when we also add them to the channel below.
        flags_dict = getattr(self, "flags", None) or {}
        added_beneficiary_names_set = set(flags_dict.get("_added_beneficiaries") or [])
        for beneficiary_name in sorted(added_beneficiary_names_set):
            self._notify_referents_beneficiary_added(beneficiary_name)

        # Add missing referents (admins) and notify
        for user_id in sorted(desired_referents - existing_members):
            self._add_user_to_channel(user_id, is_admin=True)
            self._notify_referent_assigned(user_id)

        # Ensure referents have admin flag set
        for user_id in sorted(desired_referents & existing_members):
            self._add_user_to_channel(user_id, is_admin=True)

        # Add missing beneficiaries (non-admin) and notify referents
        beneficiaries_to_add = desired_beneficiaries - existing_members
        for user_id in sorted(beneficiaries_to_add):
            self._add_user_to_channel(user_id, is_admin=False)
        # Notify referents about beneficiaries added
        # We need beneficiary names to compose the message with nickname; map user_id back to beneficiary
        if beneficiaries_to_add:
            # Build mapping user_id -> beneficiary name
            user_to_beneficiary = {}
            for row in (self.beneficiaries or []):
                name = getattr(row, "beneficiary", None)
                if not name:
                    continue
                uid = frappe.db.get_value("Beneficiary", name, "frappe_user")
                if uid in beneficiaries_to_add:
                    user_to_beneficiary[uid] = name
            for uid, ben_name in user_to_beneficiary.items():
                # Skip notifying again if already notified via the name-based path above
                if ben_name not in added_beneficiary_names_set:
                    self._notify_referents_beneficiary_added(ben_name)

        # Remove members no longer desired (exclude bot and Administrator)
        protected = set([m for m in [bot_email, "Administrator"] if m])
        desired_all = desired_referents | desired_beneficiaries | protected
        for user_id in sorted(existing_members - desired_all):
            self._remove_user_from_channel(user_id)

    def _notify_referent_assigned(self, user_id: str) -> None:
        try:
            bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
            if not bot_user:
                return
            # Ensure target user can receive Raven messages
            if not self._ensure_raven_user(user_id):
                return
            current_user = frappe.session.user
            current_lang = frappe.local.lang
            from raven.api.raven_channel import create_direct_message_channel
            from raven.api.raven_message import send_message
            try:
                # Impersonate the bot user
                frappe.set_user(bot_user)

                # Set language of target user if available, before building the message
                target_lang = frappe.get_cached_value("User", user_id, "language")
                if target_lang:
                    frappe.local.lang = target_lang

                # Create or fetch DM channel bot <-> referent
                channel_result = create_direct_message_channel(user_id)
                channel_id = channel_result if isinstance(channel_result, str) else channel_result.name

                # Build and send the message (split in two translatable lines)
                community_title = self.community_name or self.name
                header_line = _("🔔 You have been assigned to the community") + f' "{community_title}".'
                group_line = _("👥 The community chat group is available.")
                message = f"{header_line}\n{group_line}"

                send_message(channel_id=channel_id, text=message)
            finally:
                # Restore original user and language
                frappe.set_user(current_user)
                frappe.local.lang = current_lang
        except Exception as e:
            _log_error(
                title="Community Notify Referent Error",
                message=f"Failed to notify referent {user_id} for Community {self.name}: {str(e)}",
            )

    def _notify_referents_beneficiary_added(self, beneficiary_name: str) -> None:
        try:
            beneficiary_doc = frappe.get_doc("Beneficiary", beneficiary_name)
            nickname_info = f", {beneficiary_doc.nickname}" if getattr(beneficiary_doc, "nickname", None) else ""
            bot_user = frappe.db.get_single_value("Connectiam Global Settings", "bot_user")
            if not bot_user:
                return
            current_user = frappe.session.user
            current_lang = frappe.local.lang
            from raven.api.raven_channel import create_direct_message_channel
            from raven.api.raven_message import send_message
            try:
                # Iterate current referents after save
                referent_users = [getattr(r, "user", None) for r in (self.referents or []) if getattr(r, "user", None)]
                for user_id in referent_users:
                    # Skip if user record missing
                    if not frappe.db.exists("User", user_id):
                        continue
                    # Ensure referent can receive Raven messages
                    if not self._ensure_raven_user(user_id):
                        continue
                    try:
                        # Impersonate the bot user for sending
                        frappe.set_user(bot_user)
                        # Set language of target user if available before building message
                        target_lang = frappe.get_cached_value("User", user_id, "language")
                        if target_lang:
                            frappe.local.lang = target_lang

                        # Create or get DM channel
                        channel_result = create_direct_message_channel(user_id)
                        channel_id = channel_result if isinstance(channel_result, str) else channel_result.name

                        # Build and send message (split in two translatable lines)
                        community_title = self.community_name or self.name
                        nickname_text = (", " + beneficiary_doc.nickname) if getattr(beneficiary_doc, "nickname", None) else ""
                        header_line = _("🔔 A new beneficiary") + nickname_text + " " + _("has been added to your community") + f' "{community_title}".'
                        group_line = _("👥 They have been added to the community chat group.")
                        message = f"{header_line}\n{group_line}"

                        send_message(channel_id=channel_id, text=message)
                    finally:
                        frappe.set_user(current_user)
                        frappe.local.lang = current_lang
            finally:
                frappe.set_user(current_user)
                frappe.local.lang = current_lang
        except Exception as e:
            _log_error(
                title="Community Notify Beneficiary Added Error",
                message=f"Failed to notify referents about new beneficiary {beneficiary_name} in Community {self.name}: {str(e)}",
            )

    def _ensure_raven_user(self, user_id: str) -> bool:
        """Ensure the given User has the Raven User role/doc so they can be notified.
        Returns True if ensured, False otherwise.
        """
        try:
            if frappe.db.exists("Raven User", user_id):
                return True
            if not frappe.db.exists("User", user_id):
                return False
            user_doc = frappe.get_doc("User", user_id)
            has_raven_role = False
            try:
                has_raven_role = any(getattr(r, "role", None) == "Raven User" for r in (user_doc.roles or []))
            except Exception:
                has_raven_role = False
            if not has_raven_role:
                user_doc.append("roles", {"role": "Raven User"})
                user_doc.save(ignore_permissions=True)
            return bool(frappe.db.exists("Raven User", user_id))
        except Exception:
            return False

    def _update_raven_channel_metadata_if_changed(self) -> None:
        """If community title/description changed, mirror those to the Raven Channel.

        Only updates when a change is detected in before_save; avoids extra writes on no-op saves.
        """
        if not getattr(self, "raven_channel", None):
            return

        needs_name_update = bool(getattr(self.flags, "_community_name_changed", False))
        needs_desc_update = bool(getattr(self.flags, "_description_changed", False))

        if not (needs_name_update or needs_desc_update):
            return

        try:
            if not frappe.db.exists("Raven Channel", self.raven_channel):
                return
            channel_doc = frappe.get_doc("Raven Channel", self.raven_channel)
            if needs_name_update:
                channel_doc.channel_name = self.community_name or self.name
            if needs_desc_update:
                channel_doc.channel_description = (self.description or "")
            channel_doc.save(ignore_permissions=True)
        except Exception as e:
            _log_error(
                title="Community Raven Channel Meta Update Error",
                message=f"Failed to update Raven Channel metadata for Community {self.name}: {str(e)}",
            )


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def allowed_community_users(doctype, txt, searchfield, start, page_len, filters):
    """Link field search query: returns Users who are linked from Referent/Volunteer via `frappe_user`.

    This is used by the child table field `user` under the Community.referents grid.
    """
    allowed = list(_get_allowed_community_user_names())

    # Exclude users already present in the referents grid if provided
    exclude_users = []
    try:
        if filters and isinstance(filters, dict):
            raw = filters.get("exclude_users")
            if isinstance(raw, str):
                # Could arrive JSON-encoded from client
                try:
                    exclude_users = json.loads(raw)
                except Exception:
                    exclude_users = []
            elif isinstance(raw, (list, tuple, set)):
                exclude_users = list(raw)
    except Exception:
        exclude_users = []

    if exclude_users:
        exclude_set = set([u for u in exclude_users if u])
        if exclude_set:
            allowed = [u for u in allowed if u not in exclude_set]

    if txt:
        lowered = txt.lower()
        allowed = [u for u in allowed if lowered in u.lower()]

    allowed.sort()

    # Return as list of [name] rows per Frappe link search expectations
    slice_start = int(start or 0)
    slice_end = slice_start + int(page_len or 20)
    return [[u] for u in allowed[slice_start:slice_end]]


def _get_allowed_community_user_names() -> set:
    """Compute the set of User IDs allowed in the Community.referents grid.

    Allowed users are the union of `frappe_user` values from Referent and Volunteer doctypes,
    plus Users who have the Volunteer or Referent roles assigned; then filtered to
    only those Users who belong to at least one of the current user's workspaces.
    """
    try:
        referent_users = frappe.get_list(
            "Referent", filters={"frappe_user": ["is", "set"]}, pluck="frappe_user"
        )
    except Exception:
        referent_users = []

    try:
        volunteer_users = frappe.get_list(
            "Volunteer", filters={"frappe_user": ["is", "set"]}, pluck="frappe_user"
        )
    except Exception:
        volunteer_users = []

    # Also include any User that has the Volunteer or Referent roles
    try:
        role_user_parents = frappe.get_all(
            "Has Role",
            filters={
                "parenttype": "User",
                "role": ["in", ["Volunteer", "Referent"]],
            },
            pluck="parent",
            ignore_permissions=True,
        )
    except Exception:
        role_user_parents = []

    # Filter out falsy values and build a candidate set
    combined = set(
        [u for u in (referent_users or []) + (volunteer_users or []) + (role_user_parents or []) if u]
    )

    # Restrict to members of the current user's workspace(s)
    try:
        current_user = frappe.session.user
    except Exception:
        current_user = None

    if not current_user:
        return set()

    try:
        current_user_workspaces = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"user": current_user},
            pluck="workspace",
            ignore_permissions=True,
        )
    except Exception:
        current_user_workspaces = []

    if not current_user_workspaces:
        return set()

    try:
        workspace_users = frappe.get_all(
            "Connectiam Workspace Member",
            filters={"workspace": ["in", list(current_user_workspaces)]},
            pluck="user",
            ignore_permissions=True,
        )
    except Exception:
        workspace_users = []

    workspace_user_set = set([u for u in (workspace_users or []) if u])
    return combined & workspace_user_set


# --- local helpers ---
def _log_error(*, title: str, message: str) -> None:
    """Log error with safe title length and explicit keyword args.

    Frappe Error Log title field is limited (typically 140 chars). To avoid
    automatic truncation warnings and parameter-order confusion, we always pass
    keyword arguments and pre-truncate the title.
    """
    try:
        safe_title = (title or "Error")
        # Soft truncate title to 140 chars to fit Error Log subject field
        if len(safe_title) > 140:
            safe_title = safe_title[:137] + "..."
        frappe.log_error(title=safe_title, message=message)
    except Exception:
        # Best-effort: avoid raising inside error logging
        pass

