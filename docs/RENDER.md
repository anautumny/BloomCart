# Deploy BloomCart on Render

One Render **Web Service** serves both the built frontend and the Python backend.
Firebase remains responsible for authentication, products, carts and orders. The
app and its HttpOnly session cookie share the same HTTPS origin.

Use the committed `Dockerfile`; do not create a Static Site. It includes Node 24
and Python 3.13, builds the frontend once, and starts one Python process serving
both parts on Render's `PORT`. Source: [Reflex self-hosting](https://reflex.dev/docs/hosting/self-hosting/).

## Create the service

1. Open [Deploy to Render](https://render.com/deploy?repo=https://github.com/anautumny/bloomCraft).
2. Sign in and authorize access to `anautumny/bloomCraft` if asked.
3. Apply the Blueprint from `render.yaml`, branch `main`. It selects Docker, the
   Free plan and `/ping` as the health check. Alternatively, create a Web Service
   from that repository, select **Docker**, use `./Dockerfile`, and select Free.
4. Set `FIREBASE_PROJECT_ID` and `FIREBASE_API_KEY` using the public Firebase Web
   configuration already used by your local app. `FIREBASE_AUTH_DOMAIN` is optional
   if the project's default `<project-id>.firebaseapp.com` domain is correct.
5. In the service's **Environment → Secret Files**, add a file named
   `firebase-service-account.json`. Use the contents of your existing local Firebase
   service-account JSON. Keep it in Render's secret-file editor; never commit the
   private key to GitHub or paste it into chat.
6. Keep `GOOGLE_APPLICATION_CREDENTIALS=/etc/secrets/firebase-service-account.json`
   and `FIREBASE_HISTORY_INDEXED=false`, as supplied by the Blueprint. Add the
   secret file before starting the first deployment, or redeploy after adding it.
7. Deploy and wait for the service to become Live. Render's `RENDER_EXTERNAL_URL`
   supplies the public URL automatically. You do not need to set a backend URL,
   configure a second service, or run an additional database.

The Firebase Web API key is public client configuration and is included in the
Google sign-in UI. The service-account private key is separate: it is mounted
only at runtime and is excluded from both Git and the Docker build context.
See [Render secret files](https://render.com/docs/configure-environment-variables).

For a custom domain, set `BLOOMCART_PUBLIC_URL` to its exact HTTPS origin, without
a path, and choose **Save, rebuild, and deploy**. Both the frontend and backend
must be rebuilt together when changing this URL or Firebase's public config.

## Enable Google sign-in

In **Firebase Console → Authentication → Settings → Authorized domains**, add the
service's exact hostname, for example `bloomcart-xxxx.onrender.com`, without
`https://`. Add a custom hostname as well if you use one. Keep the Google provider
enabled. Email/password registration continues to require email confirmation.

## Check the deployment

- Open the service's public URL and its `/ping` endpoint.
- Log in, then open `/shop` in another tab and verify the session is restored.
- Search, customize a flower and add arrangements to your cart.
- Select only the items you want to order and check the selected total.
- Complete an intended demo payment; confirm the other cart items remain.
- View My orders, create a flower letter, and open its shared URL while signed out.
- Check admin access and logout across tabs.

Keep **one instance and one worker**. Current Reflex UI state and cookie handoffs
use process memory; durable accounts, sessions, inventory and orders use Firebase.
Docker starts from the locked frontend packages in `reflex.lock/`.

Render's Free service can sleep after inactivity, and waking may take about a
minute. Orders and accounts remain in Firestore. See [Free service limits](https://render.com/docs/free).

Local tests validate configuration, production export, and the combined ASGI app.
A Docker engine and Render account access are needed to verify the actual image
and deployment. A successful local export alone does not mean the site is live.
