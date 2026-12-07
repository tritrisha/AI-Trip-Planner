const upstream = process.env.TRIPWISE_BACKEND_URL ?? 'http://127.0.0.1:8000';
export default {
  turbopack: { root: import.meta.dirname },
  async rewrites() {
    return [{ source: '/api/tripwise/:path*', destination: upstream + '/:path*' }];
  },
};
