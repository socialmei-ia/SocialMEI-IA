/* Public configuration for the isolated localhost preview; no secrets. */
const SOCIALMEI_CONFIG = Object.freeze({
  environment: "private-installation",
  n8nMessagesUrl: null,
  n8nAuthHeader: null,
  auth: { mode: "remote", apiBaseUrl: "/api/v1" },
  clientes: { mode: "remote", apiBaseUrl: "/api/v1", workspaceKey: "preview" },
  produtos: { mode: "remote", apiBaseUrl: "/api/v1", workspaceKey: "preview" },
  vendas: { mode: "remote", apiBaseUrl: "/api/v1", workspaceKey: "preview" },
  financeiro: { mode: "remote", apiBaseUrl: "/api/v1", workspaceKey: "preview" },
  contentPreparation: { mode: "disabled" },
  instagramSimulation: { mode: "disabled" },
  instagramPublisher: { mode: "disabled" },
});
