-- Rehearsed ACL supplement for the 047-060 objects without migration grants.
-- Apply after the migration chain as the owner, in a single transaction.
GRANT SELECT, INSERT ON TABLE
    socialmei.mei_tracking_revisions,
    socialmei.crm_financeiro_liquidacoes,
    socialmei.mei_das_revisions,
    socialmei.editorial_draft_revisions,
    socialmei.editorial_draft_assets,
    socialmei.stock_movements
TO socialmei_candidate040;

GRANT SELECT ON TABLE socialmei.crm_financeiro_caixa TO socialmei_candidate040;
GRANT UPDATE (estornado_em, estornado_por, motivo_estorno)
ON TABLE socialmei.crm_financeiro_liquidacoes TO socialmei_candidate040;
-- PostgreSQL requires UPDATE privilege on a column for FOR KEY SHARE.
GRANT UPDATE (id) ON TABLE socialmei.editorial_draft_assets TO socialmei_candidate040;
