import 'reflect-metadata';
import { Module, ValidationPipe } from '@nestjs/common';
import { NestFactory } from '@nestjs/core';
import type { NestExpressApplication } from '@nestjs/platform-express';
import { TypeOrmModule } from '@nestjs/typeorm';
import { AgentService } from './agent.service.js';
import { CompaniesController, EvaluationsController, ResearchController, SystemController } from './controllers.js';
import { Company, EvaluationRun, Requirement, ResearchRun, Source } from './entities.js';

const entities = [Company, ResearchRun, Requirement, Source, EvaluationRun];

@Module({
  imports: [
    TypeOrmModule.forRoot({
      type: 'postgres', url: process.env.DATABASE_URL ?? 'postgres://corplaw:corplaw@localhost:5432/corplaw',
      entities, synchronize: false, installExtensions: false,
      extra: { max: Number(process.env.DB_POOL_MAX ?? 10) },
    }),
    TypeOrmModule.forFeature(entities),
  ],
  controllers: [CompaniesController, ResearchController, EvaluationsController, SystemController],
  providers: [AgentService],
})
class AppModule {}

const app = await NestFactory.create<NestExpressApplication>(AppModule);
app.setGlobalPrefix('api');
app.useGlobalPipes(new ValidationPipe({ whitelist: true, forbidNonWhitelisted: true, transform: true }));
await app.listen(Number(process.env.PORT ?? 3000), process.env.HOST ?? '0.0.0.0');
