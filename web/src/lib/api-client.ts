import type { paths } from "@/types/api";

type HttpMethod = "get" | "post" | "put" | "patch" | "delete";

type Simplify<T> = { [K in keyof T]: T[K] } & {};
type EmptyObject = Record<never, never>;

type PathWithMethod<M extends HttpMethod> = {
  [P in keyof paths]: M extends keyof paths[P] ? P : never;
}[keyof paths];

type Operation<
  P extends keyof paths,
  M extends HttpMethod,
> = M extends keyof paths[P] ? Extract<paths[P][M], object> : never;

type OperationParameters<Op> = Op extends { parameters: infer P } ? P : never;

type PathParams<Op> = OperationParameters<Op> extends { path: infer P }
  ? P
  : never;

type QueryParams<Op> = OperationParameters<Op> extends { query: infer P }
  ? P
  : OperationParameters<Op> extends { query?: infer P }
    ? P
    : never;

type JsonRequestBody<Op> = Op extends {
  requestBody: { content: { "application/json": infer Body } };
}
  ? Body
  : never;

type OperationResponses<Op> = Op extends { responses: infer R } ? R : never;

type JsonResponseBody<Resp> = Resp extends {
  content: { "application/json": infer Body };
}
  ? Body
  : void;

type SuccessResponse<Op> = JsonResponseBody<
  | (OperationResponses<Op> extends { 200: infer R } ? R : never)
  | (OperationResponses<Op> extends { 201: infer R } ? R : never)
  | (OperationResponses<Op> extends { 202: infer R } ? R : never)
  | (OperationResponses<Op> extends { 204: infer R } ? R : never)
>;

type IsNever<T> = [T] extends [never] ? true : false;

type QuerySection<Op> = IsNever<QueryParams<Op>> extends true
  ? EmptyObject
  : { query?: QueryParams<Op> };

type ParamsSection<Op> = IsNever<PathParams<Op>> extends true
  ? IsNever<QueryParams<Op>> extends true
    ? EmptyObject
    : { params?: QuerySection<Op> }
  : { params?: { path: PathParams<Op> } & QuerySection<Op> };

type BodySection<Op> = IsNever<JsonRequestBody<Op>> extends true
  ? EmptyObject
  : { body: JsonRequestBody<Op> };

type RequestOptions<Op> = Simplify<ParamsSection<Op> & BodySection<Op>>;
type RequestArgTuple<Op> = [options?: RequestOptions<Op>];

type Requester = <T>(endpoint: string, options?: RequestInit) => Promise<T>;

type PrimitiveQueryValue = string | number | boolean;

function buildUrl(
  pathTemplate: string,
  options?: {
    params?: {
      path?: Record<string, string | number | boolean | null | undefined>;
      query?: Record<string, PrimitiveQueryValue | PrimitiveQueryValue[] | null | undefined>;
    };
  },
): string {
  let endpoint = pathTemplate;
  const pathParams = options?.params?.path;
  if (pathParams) {
    for (const [key, value] of Object.entries(pathParams)) {
      endpoint = endpoint.replace(`{${key}}`, encodeURIComponent(String(value ?? "")));
    }
  }

  const query = new URLSearchParams();
  const queryParams = options?.params?.query;
  if (queryParams) {
    for (const [key, value] of Object.entries(queryParams)) {
      if (value == null) {
        continue;
      }
      if (Array.isArray(value)) {
        for (const item of value) {
          query.append(key, String(item));
        }
        continue;
      }
      query.set(key, String(value));
    }
  }

  const qs = query.toString();
  return qs ? `${endpoint}?${qs}` : endpoint;
}

export function createApiClient(requester: Requester) {
  function call(
    method: string,
    path: string,
    options?: {
      params?: {
        path?: Record<string, string | number | boolean | null | undefined>;
        query?: Record<string, PrimitiveQueryValue | PrimitiveQueryValue[] | null | undefined>;
      };
      body?: unknown;
    },
  ) {
    const endpoint = buildUrl(path as string, options as Parameters<typeof buildUrl>[1]);
    return requester(endpoint, {
      method,
      body: options?.body === undefined ? undefined : JSON.stringify(options.body),
    });
  }

  return {
    GET<P extends PathWithMethod<"get">>(
      path: P,
      ...args: RequestArgTuple<Operation<P, "get">>
    ) {
      return call("GET", path as string, args[0]) as Promise<SuccessResponse<Operation<P, "get">>>;
    },
    POST<P extends PathWithMethod<"post">>(
      path: P,
      ...args: RequestArgTuple<Operation<P, "post">>
    ) {
      return call("POST", path as string, args[0]) as Promise<SuccessResponse<Operation<P, "post">>>;
    },
    PUT<P extends PathWithMethod<"put">>(
      path: P,
      ...args: RequestArgTuple<Operation<P, "put">>
    ) {
      return call("PUT", path as string, args[0]) as Promise<SuccessResponse<Operation<P, "put">>>;
    },
    PATCH<P extends PathWithMethod<"patch">>(
      path: P,
      ...args: RequestArgTuple<Operation<P, "patch">>
    ) {
      return call("PATCH", path as string, args[0]) as Promise<SuccessResponse<Operation<P, "patch">>>;
    },
    DELETE<P extends PathWithMethod<"delete">>(
      path: P,
      ...args: RequestArgTuple<Operation<P, "delete">>
    ) {
      return call("DELETE", path as string, args[0]) as Promise<SuccessResponse<Operation<P, "delete">>>;
    },
  };
}
