# Stage 1: Build React 19 Application
FROM node:22-alpine AS builder

WORKDIR /app

# Copy dependency specifications
COPY package.json ./

# Install dependencies
RUN npm install

# Copy source files
COPY . .

# Build production bundle
RUN npm run build

# Stage 2: Serve via Nginx Alpine
FROM nginx:alpine

# Copy custom nginx configuration for SPA routing
COPY nginx.conf /etc/nginx/conf.d/default.conf

# Copy build artifacts
COPY --from=builder /app/dist /usr/share/nginx/html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
