from scripts.apps.surface import surface


SURFACES = {
    'access': surface({
        'ribbon': '.access-ribbon', 'tools': '.ribbon-tools', 'navigation': '.access-nav',
        'object': '.nav-object.selected', 'tabs': '.access-tabs', 'active-tab': '.access-tab.active',
        'main': '.access-main', 'status': '.access-status', 'sheet': '.access-sheet',
        'grid': '.sheet-data', 'cell': '.sheet-cell.selected', 'totals': '.sheet-total',
        'records': '.record-bar', 'designer': '.table-design', 'field': '.field-row.selected',
        'properties': '.field-properties', 'help': '.field-help', 'diagram': '.relationship-map',
        'table': '.relation-table.selected', 'relation': '.edit-relationship', 'integrity': '.integrity',
        'query': '.query-design', 'qbe': '.qbe-grid', 'criteria': '.qbe-criteria',
        'sql': '.access-sql', 'selection': '.sql-selection', 'parameter': '.query-parameter',
        'form': '.access-form', 'control': '.form-control.selected', 'subform': '.subform',
        'report': '.access-report', 'page': '.report-page', 'group': '.report-group',
        'detail': '.report-detail', 'design': '.design-surface', 'property-sheet': '.property-sheet',
        'design-control': '.design-control.selected',
    }, version='2019', locales=('zh-CN', 'en-US')),
}
