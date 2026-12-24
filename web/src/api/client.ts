import axios from "axios";

/** 统一 axios 实例;业务代码只 import 各域 api,不直接用 axios */
export const api = axios.create({
  baseURL: "/api",
  timeout: 10_000,
});
