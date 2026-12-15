// Exercise the real routers and session store; replace only the remote identity client and Graph.
const assert = require('assert').strict;
const http = require('http');
const { once } = require('events');

async function listen(server) {
    server.listen(0, '127.0.0.1');
    await once(server, 'listening');
    return `http://127.0.0.1:${server.address().port}`;
}

async function run() {
    let graphRequest;
    const graph = http.createServer((req, res) => {
        graphRequest = [req.method, req.url, req.headers.authorization];
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ displayName: 'Mock Graph profile' }));
    });
    let app;
    try {
        Object.assign(process.env, {
            GRAPH_API_ENDPOINT: await listen(graph) + '/',
            CLOUD_INSTANCE: 'https://login.microsoftonline.com/', TENANT_ID: 'test',
            CLIENT_ID: 'test-client', CLIENT_SECRET: 'not-a-credential',
            EXPRESS_SESSION_SECRET: 'offline-only', REDIRECT_URI: 'http://localhost:3000/auth/redirect',
            POST_LOGOUT_REDIRECT_URI: 'http://localhost:3000'
        });
        const provider = require('../auth/AuthProvider');
        provider.msalConfig.auth.cloudDiscoveryMetadata = '{}';
        provider.msalConfig.auth.authorityMetadata = '{}';
        let authorize, redeem, silent, deserialized;
        const account = { username: 'mock-user', idTokenClaims: {} };
        provider.getMsalInstance = () => ({
            getAuthCodeUrl: async params => {
                authorize = params;
                return 'https://identity.invalid/authorize';
            },
            acquireTokenByCode: async params => {
                redeem = params;
                return { account, idToken: 'offline-id' };
            },
            acquireTokenSilent: async params => {
                silent = params;
                return { account, accessToken: 'offline-access' };
            },
            getTokenCache: () => ({ serialize: () => 'mock-cache', deserialize: value => { deserialized = value; } })
        });
        app = http.createServer(require('../app'));
        const base = await listen(app);
        const axios = require('axios').create({ baseURL: base, proxy: false, maxRedirects: 0, validateStatus: () => true });
        const redirect = (response, target) => {
            assert.equal(response.status, 302);
            assert.equal(response.headers.location, target);
        };
        redirect(await axios.get('/users/profile'), '/auth/signin');
        const login = await axios.get('/auth/signin');
        redirect(login, 'https://identity.invalid/authorize');
        assert.equal(authorize.responseMode, 'form_post');
        assert.equal(authorize.redirectUri, process.env.REDIRECT_URI);
        assert.equal(authorize.codeChallengeMethod, 'S256');
        console.log('PASS sign-in redirect');

        const headers = { Cookie: login.headers['set-cookie'][0].split(';')[0] };
        redirect(await axios.post('/auth/redirect', new URLSearchParams({ state: authorize.state, code: 'offline-code' }), { headers }), '/');
        assert.equal(redeem.code, 'offline-code');
        assert.equal(require('crypto').createHash('sha256').update(redeem.codeVerifier).digest('base64url'), authorize.codeChallenge);
        assert.match((await axios.get('/', { headers })).data, /Hi mock-user!/);
        console.log('PASS callback and authenticated session');

        redirect(await axios.get('/auth/acquireToken', { headers }), '/users/profile');
        assert.deepEqual(silent, { account, scopes: ['User.Read'] });
        assert.equal(deserialized, 'mock-cache');
        const profile = await axios.get('/users/profile', { headers });
        assert.equal(profile.status, 200);
        assert.match(profile.data, /Mock Graph profile/);
        assert.deepEqual(graphRequest, ['GET', '/v1.0/me', 'Bearer offline-access']);
        console.log('PASS delegated Graph profile (HTTP mock)');

        redirect(await axios.get('/auth/signout', { headers }), provider.msalConfig.auth.authority +
            '/oauth2/v2.0/logout?post_logout_redirect_uri=' + process.env.POST_LOGOUT_REDIRECT_URI);
        redirect(await axios.get('/users/profile', { headers }), '/auth/signin');
        console.log('PASS logout invalidates session');
    } finally {
        if (app) app.close();
        graph.close();
    }
}

run().catch(error => { console.error(error.message); process.exitCode = 1; });
