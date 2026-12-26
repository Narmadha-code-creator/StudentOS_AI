import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'ai.studentos.app',
  appName: 'StudentOS AI',
  webDir: 'dist',
  server: {
    androidScheme: 'https',
  },
};

export default config;
