from app.service.s3 import S3ClientManager


def modifying_data(asset_obj_list):
    for asset in asset_obj_list:
        response = {
            'asset_id': asset.id if asset.id else None,
            'asset_invoice_number': asset.asset_invoice_number if asset.asset_invoice_number else None,
            'Asset_number': asset.asset_number if asset.asset_number else None,
            'Asset_brand': asset.asset_brand if asset.asset_brand  else None,
            'Asset_config': asset.asset_config if asset.asset_config else None,
            'Asset_model': asset.asset_model if asset.asset_model else None,
            'Asset_type': asset.asset_type if asset.asset_type else None,
            'Asset_serial_number': asset.asset_serial_number if asset.asset_serial_number else None,
            'Asset_purchase_date': asset.asset_purchase if asset.asset_purchase else None,
            'Asset_cost': asset.asset_cost if asset.asset_cost else None,
            'Asset_Warrenty': asset.asset_warranty_expires_date if asset.asset_warranty_expires_date else None,
            'Asset_Status': asset.status if asset.status else None,
            'Employee_id': asset.employee_id if asset.employee_id else None,
            'EmployeeAssset_type': asset.EmployeeAssset_type if asset.EmployeeAssset_type else None,
            'Employee_name': asset.employee_first_name +  ' ' + asset.employee_last_name if asset.employee_first_name and asset.employee_last_name and asset.EmployeeAssset_type.lower() == 'assign' else None,
            'asset_image_document_key': asset.asset_image_document_key,
            'asset_image_document_url': S3ClientManager().fetch_presigned_url(asset.asset_image_document_key) if asset.asset_image_document_key else None,
            'asset_invoice_document_key': asset.asset_invoice_document_key,
            'asset_invoice_document_url': S3ClientManager().fetch_presigned_url(asset.asset_invoice_document_key) if asset.asset_invoice_document_key else None,
            'company_id': asset.company_id,
            'company_name': asset.company_name
        }
    return response