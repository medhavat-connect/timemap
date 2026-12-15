import { z } from "zod";

export const strongPasswordSchema = z
  .string()
  .min(10, "Password must be at least 10 characters long.")
  .max(128, "Password must not exceed 128 characters.")
  .regex(/[A-Z]/, "Password must contain at least one uppercase letter.")
  .regex(/[a-z]/, "Password must contain at least one lowercase letter.")
  .regex(/[0-9]/, "Password must contain at least one number.")
  .regex(/[^A-Za-z0-9]/, "Password must contain at least one special character.");

export const setupPasswordSchema = z
  .string()
  .min(8, "Password must be at least 8 characters long.")
  .max(128)
  .regex(/[A-Z]/, "Must contain an uppercase letter.")
  .regex(/[a-z]/, "Must contain a lowercase letter.")
  .regex(/[0-9]/, "Must contain a digit.");

export const emailSchema = z
  .string()
  .trim()
  .toLowerCase()
  .regex(
    /^[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,63}$/,
    "Enter a valid email address."
  );

export const cycleTypeSchema = z.enum(["WEEKLY", "FORTNIGHT"]);
export const weekdaySchema = z.enum([
  "MONDAY",
  "TUESDAY",
  "WEDNESDAY",
  "THURSDAY",
  "FRIDAY",
  "SATURDAY",
  "SUNDAY",
]);

export const loginSchema = z.object({
  email: emailSchema,
  password: z.string().min(1, "Password is required."),
});

export const setupAdminInputSchema = z.object({
  employee_code: z.string().trim().min(2, "Min 2 chars").max(30),
  full_name: z.string().trim().min(2, "Min 2 chars").max(120),
  email: emailSchema,
  password: setupPasswordSchema,
});

export const setupInitializeSchema = z
  .object({
    license_key: z
      .string()
      .trim()
      .min(10, "Enter a valid Medhavat Ed25519 subscription key."),
    super_admin: setupAdminInputSchema,
    include_client_admin: z.boolean().default(true),
    client_admin: setupAdminInputSchema.optional(),
    settings: z
      .object({
        company_name: z.string().trim().min(2).max(150).optional(),
        cycle_type: cycleTypeSchema.default("FORTNIGHT"),
        daily_max_hours: z.coerce.number().gt(0).lte(24).default(8),
        weekly_target_hours: z.coerce.number().gt(0).lte(168).default(40),
        overtime_allowed: z.boolean().default(true),
        max_daily_hard_cap: z.coerce.number().gt(0).lte(24).default(16),
        submission_deadline_day: weekdaySchema.default("FRIDAY"),
      })
      .refine((s) => s.max_daily_hard_cap >= s.daily_max_hours, {
        message: "Daily hard cap must be >= daily target hours.",
        path: ["max_daily_hard_cap"],
      }),
  })
  .refine(
    (data) => !data.include_client_admin || data.client_admin !== undefined,
    {
      message: "Client Admin details are required when enabled.",
      path: ["client_admin"],
    }
  );

export const roleCreateSchema = z.object({
  name: z.string().trim().min(2, "Min 2 characters").max(50),
  description: z.string().trim().max(255).optional().nullable(),
  permissions: z.array(z.string()).min(1, "Select at least one permission."),
});

export const userCreateSchema = z.object({
  employee_code: z.string().trim().min(2).max(30),
  full_name: z.string().trim().min(2).max(120),
  email: emailSchema,
  password: strongPasswordSchema,
  role_id: z.string().uuid("Select a valid role."),
  manager_id: z.string().uuid().optional().nullable().or(z.literal("")),
  annual_leave_days: z.coerce.number().min(0).max(365).default(14),
  casual_leave_days: z.coerce.number().min(0).max(365).default(6),
  sick_leave_days: z.coerce.number().min(0).max(365).default(6),
});

export const settingsUpdateSchema = z
  .object({
    company_name: z.string().trim().min(2).max(150),
    cycle_type: cycleTypeSchema,
    daily_max_hours: z.coerce.number().gt(0).lte(24),
    weekly_target_hours: z.coerce.number().gt(0).lte(168),
    overtime_allowed: z.boolean(),
    max_daily_hard_cap: z.coerce.number().gt(0).lte(24),
    submission_deadline_day: weekdaySchema,
  })
  .refine((s) => s.max_daily_hard_cap >= s.daily_max_hours, {
    message: "Max daily hard cap must be >= daily target hours.",
    path: ["max_daily_hard_cap"],
  });

export const projectCreateSchema = z.object({
  code: z
    .string()
    .trim()
    .toUpperCase()
    .min(2)
    .max(20)
    .regex(/^[A-Z0-9_-]+$/, "Use only A-Z, 0-9, _, or -"),
  name: z.string().trim().min(2).max(120),
  client_name: z.string().trim().max(120).optional().nullable(),
  is_billable: z.boolean().default(true),
  status: z.enum(["ACTIVE", "ARCHIVED"]).default("ACTIVE"),
});

export const quarterHourSchema = z.coerce
  .number()
  .min(0, "Hours cannot be negative.")
  .max(24, "Hours cannot exceed 24.00.")
  .refine(
    (val) => Math.abs(val * 4 - Math.round(val * 4)) < 1e-6,
    "Hours must be in 0.25-hour (15-min) increments."
  );

export const adjustmentCommentSchema = z.object({
  comment: z
    .string()
    .transform((s) => s.trim())
    .pipe(
      z
        .string()
        .min(10, "Mandatory adjustment comment must be at least 10 characters.")
        .max(2000)
    ),
});

export const leaveRequestSchema = z
  .object({
    leave_type: z.enum(["ANNUAL", "CASUAL", "SICK"]),
    start_date: z.string().min(10, "Select a start date."),
    end_date: z.string().min(10, "Select an end date."),
    reason: z.string().trim().min(3, "Provide a brief reason (min 3 chars).").max(2000),
  })
  .refine((data) => data.end_date >= data.start_date, {
    message: "End date must be on or after start date.",
    path: ["end_date"],
  });

export const holidayCreateSchema = z.object({
  holiday_date: z.string().min(10, "Select a date."),
  name: z.string().trim().min(2, "Min 2 characters").max(120),
  is_optional: z.boolean().default(false),
});
