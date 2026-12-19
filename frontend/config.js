// Filled in by the deploy pipeline (job deploy-frontend) before the upload to Amplify.
// Locally you can edit the values by hand.
window.KANTIN_CONFIG = {
  API_URL: "__API_URL__",                 // https://{rest-api-id}.execute-api.us-east-1.amazonaws.com/prod
  WS_URL: "__WS_URL__",                   // wss://{ws-api-id}.execute-api.us-east-1.amazonaws.com/prod
  COGNITO_DOMAIN: "__COGNITO_DOMAIN__",   // https://kantin-<name>.auth.us-east-1.amazoncognito.com
  CLIENT_ID: "__CLIENT_ID__",             // kantin-spa-client app client id
  REDIRECT_URI: "__REDIRECT_URI__",       // https://main.{app-id}.amplifyapp.com/
  APP_VERSION: "__APP_VERSION__"          // short commit SHA
};
