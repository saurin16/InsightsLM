/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string;
  readonly VITE_ALLOW_DEV_AUTH?: string;
  readonly VITE_FIREBASE_API_KEY?: string;
  readonly VITE_FIREBASE_AUTH_DOMAIN?: string;
  readonly VITE_FIREBASE_PROJECT_ID?: string;
  readonly VITE_FIREBASE_APP_ID?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

declare module "firebase/app" {
  export interface FirebaseApp {}
  export function initializeApp(options: Record<string, string | undefined>): FirebaseApp;
  export function getApps(): FirebaseApp[];
}

declare module "firebase/auth" {
  import type { FirebaseApp } from "firebase/app";

  export interface User {
    getIdToken(forceRefresh?: boolean): Promise<string>;
  }

  export interface Auth {}

  export class GoogleAuthProvider {}

  export function getAuth(app?: FirebaseApp): Auth;
  export function onAuthStateChanged(auth: Auth, callback: (user: User | null) => void): () => void;
  export function signInWithPopup(auth: Auth, provider: GoogleAuthProvider): Promise<unknown>;
  export function signOut(auth: Auth): Promise<void>;
}

