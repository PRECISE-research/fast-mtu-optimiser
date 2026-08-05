clc;clear;close all;

addpath("config\")

% Set config for OpenSim model of interest
cfg = config_Rajagopal2023();

% Run Data generation pipeline
% runTrainingPipeline(cfg);  Uncomment to run data generation. N.B: Can take a few hours

% Run Model fitting 
runFitting(cfg);

% Test 
optimisedModelMTU('scaled_test.osim','Raja',1.75,97.8,1,1,1)