import { IsBoolean, IsIn, IsInt, IsNotEmpty, IsNumber, IsOptional, IsString, IsUUID, MaxLength, Min, MinLength } from 'class-validator';

export class CompanyDto {
  @IsString() @IsNotEmpty() @MaxLength(200) name: string;
  @IsOptional() @IsIn(['private', 'public', 'opc', 'section8']) company_type?: string | null;
  @IsOptional() @IsString() @MaxLength(100) industry?: string | null;
  @IsOptional() @IsNumber() @Min(0) turnover_cr?: number | null;
  @IsOptional() @IsNumber() @Min(0) paid_up_capital_cr?: number | null;
  @IsOptional() @IsNumber() net_worth_cr?: number | null;
  @IsOptional() @IsNumber() net_profit_cr?: number | null;
  @IsOptional() @IsNumber() @Min(0) borrowings_cr?: number | null;
  @IsOptional() @IsNumber() @Min(0) deposits_cr?: number | null;
  @IsOptional() @IsInt() @Min(0) employees?: number | null;
  @IsOptional() @IsInt() @Min(0) workers?: number | null;
  @IsOptional() @IsBoolean() is_listed?: boolean | null;
  @IsOptional() @IsBoolean() is_subsidiary?: boolean | null;
  @IsOptional() @IsBoolean() is_holding?: boolean | null;
  @IsOptional() @IsBoolean() parent_is_public?: boolean | null;
  @IsOptional() @IsBoolean() uses_power?: boolean | null;
  @IsOptional() @IsBoolean() has_foreign_investment?: boolean | null;
  @IsOptional() @IsBoolean() has_msme_dues_over_45_days?: boolean | null;
}

export class ResearchDto {
  @IsOptional() @IsUUID() company_id?: string;
  @IsString() @MinLength(3) @MaxLength(2000) question: string;
}
