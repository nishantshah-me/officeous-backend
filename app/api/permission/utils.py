def transform_response(current_response):
    transformed = {}
    permission_names = [
        "view", "view_all", "view_team", "edit", "edit_all", "edit_team", 
        "delete", "delete_all", "delete_team", "add", "allow_sensitive"
    ]
    for item in current_response:
        resource_name = item.name
        permissions = {}
        for perm in permission_names:
            permissions[perm] = {"name": perm, "is_selected": getattr(item, perm, False)}
        transformed[resource_name] = {"permission":list(permissions.values()), "permission_id": item.id}
    return transformed

